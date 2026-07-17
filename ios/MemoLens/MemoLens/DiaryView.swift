import PhotosUI
import SwiftUI
import UIKit

@MainActor
final class DiaryViewModel: ObservableObject {
    enum FailedOperation: Equatable {
        case generation
        case save
    }

    @Published var style: DiaryStyle = .natural
    @Published var userInput = ""
    @Published var draftTitle = ""
    @Published var draftParagraphTexts: [String] = []
    @Published private(set) var photos: [PreparedPhoto] = []
    @Published private(set) var extraction: EventExtractionResponse?
    @Published private(set) var timeline: EventTimelineResponse?
    @Published private(set) var diary: DiaryRecord?
    @Published private(set) var error: APIError?
    @Published private(set) var failedOperation: FailedOperation?
    @Published private(set) var isPreparing = false
    @Published private(set) var isWorking = false
    @Published private(set) var isSaving = false
    @Published private(set) var statusText = ""
    @Published private(set) var pipelineProgress = 0.0

    private let client: any APIClient
    private var pipelineTask: Task<Void, Never>?
    private var saveTask: Task<Void, Never>?
    private var pipelineGeneration: UUID?
    private var saveGeneration: UUID?
    private var selectionGeneration = UUID()

    init(client: any APIClient) {
        self.client = client
    }

    var canGenerate: Bool {
        (3 ... 8).contains(photos.count) && !isPreparing && !isWorking && !isSaving
    }

    var canSave: Bool {
        diary != nil && !isWorking && !isSaving
            && !draftParagraphTexts.isEmpty
            && draftParagraphTexts.allSatisfy {
                !$0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            }
    }

    func replaceSelection(_ items: [PhotosPickerItem]) async {
        cancel()
        let generation = UUID()
        selectionGeneration = generation
        isPreparing = true
        resetPipeline(clearAssets: true)
        defer {
            if selectionGeneration == generation {
                isPreparing = false
            }
        }
        do {
            let prepared = try await PhotoPreparation.load(items, maximumCount: 8)
            guard selectionGeneration == generation else { return }
            photos = prepared
        } catch is CancellationError {
            return
        } catch let apiError as APIError {
            if selectionGeneration == generation { error = apiError }
        } catch {
            if selectionGeneration == generation { self.error = .invalidImage }
        }
    }

    func replaceSelectionData(_ sources: [Data]) throws {
        cancel()
        selectionGeneration = UUID()
        resetPipeline(clearAssets: true)
        photos = try sources.prefix(8).map { try PhotoPreparation.prepare($0) }
    }

    func clearSelection() {
        cancel()
        selectionGeneration = UUID()
        isPreparing = false
        resetPipeline(clearAssets: true)
    }

    func generate() {
        guard canGenerate else { return }
        diary = nil
        draftTitle = ""
        draftParagraphTexts = []
        startPipeline()
    }

    func retry() {
        guard (3 ... 8).contains(photos.count), !isWorking, !isSaving else { return }
        startPipeline()
    }

    func cancel() {
        pipelineTask?.cancel()
        saveTask?.cancel()
        pipelineTask = nil
        saveTask = nil
        pipelineGeneration = nil
        saveGeneration = nil
        isWorking = false
        isSaving = false
        statusText = ""
    }

    func dismissError() {
        error = nil
        failedOperation = nil
    }

    func image(for assetID: String) -> UIImage? {
        photos.first(where: { $0.asset?.id == assetID })?.image
    }

    func saveEdits() {
        guard canSave, let diary else { return }
        let normalizedParagraphs = draftParagraphTexts.map {
            $0.trimmingCharacters(in: .whitespacesAndNewlines)
        }
        guard normalizedParagraphs.allSatisfy({ !$0.isEmpty }) else {
            error = .validation("日记段落不能为空。")
            return
        }
        error = nil
        failedOperation = nil
        isSaving = true
        statusText = "正在保存日记编辑"
        let generation = UUID()
        saveGeneration = generation
        let title = draftTitle.trimmingCharacters(in: .whitespacesAndNewlines)
        saveTask = Task { [weak self] in
            await self?.runSave(
                diaryID: diary.id,
                title: title.isEmpty ? nil : title,
                paragraphTexts: normalizedParagraphs,
                generation: generation
            )
        }
    }

    private func startPipeline() {
        pipelineTask?.cancel()
        error = nil
        failedOperation = nil
        isWorking = true
        let generation = UUID()
        pipelineGeneration = generation
        pipelineTask = Task { [weak self] in
            await self?.runPipeline(generation: generation)
        }
    }

    private func runPipeline(generation: UUID) async {
        defer {
            if pipelineGeneration == generation {
                isWorking = false
                statusText = ""
                pipelineTask = nil
                pipelineGeneration = nil
            }
        }
        do {
            for index in photos.indices where photos[index].asset == nil {
                try Task.checkCancellation()
                let photoID = photos[index].id
                let upload = photos[index].upload
                statusText = "正在上传第 \(index + 1)/\(photos.count) 张图片"
                do {
                    let asset = try await client.uploadAsset(upload) { [weak self] fraction in
                        Task { @MainActor [weak self] in
                            self?.setUploadProgress(
                                fraction,
                                photoID: photoID,
                                generation: generation
                            )
                        }
                    }
                    guard pipelineGeneration == generation else { return }
                    guard let current = photos.firstIndex(where: { $0.id == photoID }) else {
                        continue
                    }
                    photos[current].asset = asset
                    photos[current].progress = 1
                    photos[current].error = nil
                } catch let apiError as APIError {
                    if pipelineGeneration == generation,
                        let current = photos.firstIndex(where: { $0.id == photoID })
                    {
                        photos[current].error = apiError
                    }
                    throw apiError
                }
            }

            try Task.checkCancellation()
            let allAssetIDs = photos.compactMap(\.asset?.id)
            guard allAssetIDs.count == photos.count else { throw APIError.invalidResponse }
            var seenAssets: Set<String> = []
            let assetIDs = allAssetIDs.filter { seenAssets.insert($0).inserted }
            guard (3 ... 8).contains(assetIDs.count) else {
                throw APIError.validation("事件抽取需要 3～8 张内容不同的图片。")
            }

            if extraction == nil {
                statusText = "正在抽取有来源的 Event"
                pipelineProgress = max(pipelineProgress, 0.5)
                let request = EventExtractionRequest(assetIds: assetIDs)
                extraction = try await client.send(
                    Endpoint<EventExtractionResponse>(
                        method: .post,
                        path: "/api/v1/events/extract",
                        body: try APIJSON.encoder().encode(request)
                    )
                )
            }
            try Task.checkCancellation()
            guard let extraction, !extraction.events.isEmpty else {
                throw APIError.validation("当前素材没有形成可用于日记的 Event。")
            }

            if timeline == nil {
                statusText = "正在构建素材时间线"
                pipelineProgress = max(pipelineProgress, 0.68)
                let request = EventTimelineRequest(eventIds: extraction.events.map(\.id))
                timeline = try await client.send(
                    Endpoint<EventTimelineResponse>(
                        method: .post,
                        path: "/api/v1/events/timeline",
                        body: try APIJSON.encoder().encode(request)
                    )
                )
            }
            try Task.checkCancellation()
            guard let timeline, !timeline.events.isEmpty else {
                throw APIError.validation("Event 时间线为空，无法生成日记。")
            }

            statusText = "正在生成可编辑的日记"
            pipelineProgress = max(pipelineProgress, 0.82)
            var seenEvents: Set<String> = []
            let orderedEventIDs = timeline.events
                .flatMap(\.eventIds)
                .filter { seenEvents.insert($0).inserted }
            let normalizedInput = userInput.trimmingCharacters(in: .whitespacesAndNewlines)
            let request = DiaryGenerateRequest(
                eventIds: orderedEventIDs,
                style: style,
                userInput: normalizedInput.isEmpty ? nil : normalizedInput
            )
            let response: DiaryGenerationResponse = try await client.send(
                Endpoint(
                    method: .post,
                    path: "/api/v1/diaries/generate",
                    body: try APIJSON.encoder().encode(request)
                )
            )
            guard pipelineGeneration == generation else { return }
            applyDiary(response.diary)
            pipelineProgress = 1
        } catch let apiError as APIError {
            if apiError != .cancelled, pipelineGeneration == generation {
                error = apiError
                failedOperation = .generation
            }
        } catch is CancellationError {
            return
        } catch {
            if pipelineGeneration == generation {
                self.error = .transport(error.localizedDescription)
                failedOperation = .generation
            }
        }
    }

    private func runSave(
        diaryID: String,
        title: String?,
        paragraphTexts: [String],
        generation: UUID
    ) async {
        defer {
            if saveGeneration == generation {
                isSaving = false
                statusText = ""
                saveTask = nil
                saveGeneration = nil
            }
        }
        do {
            let request = DiaryEditRequest(title: title, paragraphTexts: paragraphTexts)
            let updated: DiaryRecord = try await client.send(
                Endpoint(
                    method: .patch,
                    path: "/api/v1/diaries/\(diaryID)",
                    body: try APIJSON.encoder().encode(request)
                )
            )
            guard saveGeneration == generation else { return }
            applyDiary(updated)
        } catch let apiError as APIError {
            if apiError != .cancelled, saveGeneration == generation {
                error = apiError
                failedOperation = .save
            }
        } catch is CancellationError {
            return
        } catch {
            if saveGeneration == generation {
                self.error = .transport(error.localizedDescription)
                failedOperation = .save
            }
        }
    }

    private func applyDiary(_ diary: DiaryRecord) {
        self.diary = diary
        draftTitle = diary.title ?? ""
        draftParagraphTexts = diary.paragraphs.map(\.text)
    }

    private func setUploadProgress(_ progress: Double, photoID: UUID, generation: UUID) {
        guard pipelineGeneration == generation else { return }
        guard let index = photos.firstIndex(where: { $0.id == photoID }) else { return }
        photos[index].progress = min(1, max(0, progress))
        let uploadFraction = photos.reduce(0) { $0 + $1.progress } / Double(photos.count)
        pipelineProgress = max(pipelineProgress, uploadFraction * 0.45)
    }

    private func resetPipeline(clearAssets: Bool) {
        if clearAssets { photos = [] }
        extraction = nil
        timeline = nil
        diary = nil
        draftTitle = ""
        draftParagraphTexts = []
        error = nil
        failedOperation = nil
        pipelineProgress = 0
        statusText = ""
    }
}

struct DiaryView: View {
    @StateObject private var viewModel: DiaryViewModel
    @State private var pickerItems: [PhotosPickerItem] = []
    @State private var sourcePreview: DiarySourcePreview?

    init(environment: AppEnvironment) {
        _viewModel = StateObject(
            wrappedValue: DiaryViewModel(
                client: URLSessionAPIClient(
                    baseURL: environment.apiBaseURL,
                    timeout: environment.requestTimeout
                )
            )
        )
    }

    var body: some View {
        List {
            selectionSection
            configurationSection
            if viewModel.isWorking {
                Section("生成进度") {
                    ProgressView(value: viewModel.pipelineProgress)
                    Text(viewModel.statusText).foregroundStyle(.secondary)
                    Button("取消", role: .destructive) { viewModel.cancel() }
                }
            }
            if let error = viewModel.error {
                Section {
                    ErrorCard(error: error) { viewModel.dismissError() }
                    if error.isRetryable, viewModel.failedOperation == .generation {
                        Button("重试生成") { viewModel.retry() }
                            .disabled(viewModel.isWorking || viewModel.isSaving)
                    }
                    if error.isRetryable, viewModel.failedOperation == .save {
                        Button("重试保存") { viewModel.saveEdits() }
                            .disabled(viewModel.isWorking || viewModel.isSaving)
                    }
                }
            }
            if let timeline = viewModel.timeline {
                timelineSection(timeline)
            }
            if let diary = viewModel.diary {
                diarySection(diary)
            }
        }
        .navigationTitle("智能日记")
        .onChange(of: pickerItems) { _, items in
            Task { await viewModel.replaceSelection(items) }
        }
        .sheet(item: $sourcePreview) { preview in
            DiarySourcePreviewView(
                preview: preview,
                image: viewModel.image(for: preview.assetID)
            )
        }
    }

    private var selectionSection: some View {
        let pickerTitle = viewModel.photos.isEmpty ? "选择 3～8 张图片" : "重新选择图片"
        return Section("照片") {
            PhotosPicker(selection: $pickerItems, maxSelectionCount: 8, matching: .images) {
                Label(pickerTitle, systemImage: "photo.stack")
            }
            .disabled(viewModel.isWorking || viewModel.isSaving)
            if viewModel.isPreparing {
                ProgressView("正在准备图片…")
            }
            if !viewModel.photos.isEmpty {
                photoStrip
                Text("已选择 \(viewModel.photos.count)/8 张；至少需要 3 张。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Button("清除所选图片", role: .destructive) {
                    pickerItems = []
                    viewModel.clearSelection()
                }
                .disabled(viewModel.isWorking || viewModel.isSaving)
            }
        }
    }

    private var configurationSection: some View {
        Section("日记设置") {
            Picker("风格", selection: $viewModel.style) {
                Text("自然").tag(DiaryStyle.natural)
                Text("详细").tag(DiaryStyle.detailed)
                Text("极简").tag(DiaryStyle.minimal)
                Text("English").tag(DiaryStyle.english)
            }
            .pickerStyle(.segmented)
            .disabled(viewModel.isWorking || viewModel.isSaving)
            TextField("可选：补充当时的感受或背景", text: $viewModel.userInput, axis: .vertical)
                .lineLimit(2 ... 5)
                .disabled(viewModel.isWorking || viewModel.isSaving)
            Button(viewModel.diary == nil ? "生成日记" : "按当前设置重新生成") {
                viewModel.generate()
            }
            .disabled(!viewModel.canGenerate)
            .accessibilityIdentifier("generate-diary")
        }
    }

    private var photoStrip: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 10) {
                ForEach(Array(viewModel.photos.enumerated()), id: \.element.id) { index, photo in
                    VStack(alignment: .leading, spacing: 5) {
                        Image(uiImage: photo.image)
                            .resizable()
                            .scaledToFill()
                            .frame(width: 96, height: 96)
                            .clipShape(RoundedRectangle(cornerRadius: 10))
                        Text("素材 \(index + 1)").font(.caption)
                        ProgressView(value: photo.progress)
                    }
                    .frame(width: 96)
                }
            }
        }
        .listRowInsets(EdgeInsets())
    }

    @ViewBuilder
    private func timelineSection(_ timeline: EventTimelineResponse) -> some View {
        Section("Event 时间线") {
            ForEach(timeline.events) { event in
                VStack(alignment: .leading, spacing: 8) {
                    HStack {
                        Text(event.activity).font(.headline)
                        Spacer()
                        Text(timelineLabel(event))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    ForEach(event.visibleFacts, id: \.self) { fact in
                        Text("• \(fact)")
                    }
                    if !event.uncertainClaims.isEmpty {
                        Text(event.uncertainClaims.joined(separator: "；"))
                            .font(.caption)
                            .foregroundStyle(.orange)
                    }
                    sourceButtons(event.sourceIds, context: event.activity)
                }
                .padding(.vertical, 4)
            }
        }
    }

    @ViewBuilder
    private func diarySection(_ diary: DiaryRecord) -> some View {
        Section("可编辑日记") {
            TextField("日记标题（可留空）", text: $viewModel.draftTitle)
                .font(.headline)
                .disabled(viewModel.isSaving)
            ForEach(Array(diary.paragraphs.enumerated()), id: \.element.id) { index, paragraph in
                VStack(alignment: .leading, spacing: 8) {
                    Text("第 \(index + 1) 段").font(.caption).foregroundStyle(.secondary)
                    if viewModel.draftParagraphTexts.indices.contains(index) {
                        TextEditor(text: $viewModel.draftParagraphTexts[index])
                            .frame(minHeight: 90)
                            .disabled(viewModel.isSaving)
                    }
                    sourceButtons(paragraph.sourceIds, context: paragraph.text)
                }
            }
            if !diary.conflicts.isEmpty {
                ForEach(diary.conflicts, id: \.userClaim) { conflict in
                    Label(conflict.explanation, systemImage: "exclamationmark.bubble")
                        .foregroundStyle(.orange)
                }
            }
            Button("保存编辑") { viewModel.saveEdits() }
                .disabled(!viewModel.canSave)
                .accessibilityIdentifier("save-diary")
            if viewModel.isSaving {
                ProgressView("正在保存…")
            }
            Text("\(diary.provider) · \(diary.model) · \(diary.promptVersion)")
                .font(.caption.monospaced())
                .foregroundStyle(.secondary)
        }
    }

    private func sourceButtons(_ sourceIDs: [String], context: String) -> some View {
        ScrollView(.horizontal) {
            HStack(spacing: 8) {
                ForEach(sourceIDs, id: \.self) { assetID in
                    Button {
                        sourcePreview = DiarySourcePreview(assetID: assetID, context: context)
                    } label: {
                        if let image = viewModel.image(for: assetID) {
                            Image(uiImage: image)
                                .resizable()
                                .scaledToFill()
                                .frame(width: 54, height: 54)
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        } else {
                            Label("来源", systemImage: "photo")
                        }
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("查看引用素材 \(assetID)")
                }
            }
        }
    }

    private func timelineLabel(_ event: TimelineEvent) -> String {
        guard let time = event.timelineTime else { return "顺序未知" }
        return time.formatted(date: .abbreviated, time: .shortened)
    }
}

private struct DiarySourcePreview: Identifiable {
    var id: String { assetID }
    let assetID: String
    let context: String
}

private struct DiarySourcePreviewView: View {
    let preview: DiarySourcePreview
    let image: UIImage?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    if let image {
                        Image(uiImage: image)
                            .resizable()
                            .scaledToFit()
                            .clipShape(RoundedRectangle(cornerRadius: 16))
                    }
                    Text(preview.context)
                    Text(preview.assetID)
                        .font(.caption.monospaced())
                        .foregroundStyle(.secondary)
                }
                .padding()
            }
            .navigationTitle("引用素材")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("完成") { dismiss() }
                }
            }
        }
    }
}
