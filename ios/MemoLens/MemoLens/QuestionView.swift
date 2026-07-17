import PhotosUI
import SwiftUI
import UIKit

@MainActor
final class QuestionViewModel: ObservableObject {
    @Published var question = ""
    @Published private(set) var photos: [PreparedPhoto] = []
    @Published private(set) var answer: QAResponse?
    @Published private(set) var error: APIError?
    @Published private(set) var isPreparing = false
    @Published private(set) var isWorking = false
    @Published private(set) var statusText = ""

    private let client: any APIClient
    private var requestTask: Task<Void, Never>?
    private var requestGeneration: UUID?
    private var selectionGeneration = UUID()

    init(client: any APIClient) {
        self.client = client
    }

    var canSubmit: Bool {
        !photos.isEmpty && !question.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            && !isPreparing && !isWorking
    }

    var overallProgress: Double {
        guard !photos.isEmpty else { return 0 }
        return photos.reduce(0) { $0 + $1.progress } / Double(photos.count)
    }

    func replaceSelection(_ items: [PhotosPickerItem]) async {
        cancel()
        let generation = UUID()
        selectionGeneration = generation
        isPreparing = true
        answer = nil
        error = nil
        photos = []
        defer {
            if selectionGeneration == generation {
                isPreparing = false
            }
        }

        do {
            let prepared = try await PhotoPreparation.load(items, maximumCount: 12)
            guard selectionGeneration == generation else { return }
            photos = prepared
        } catch is CancellationError {
            return
        } catch let apiError as APIError {
            if selectionGeneration == generation {
                error = apiError
            }
        } catch {
            if selectionGeneration == generation {
                self.error = .invalidImage
            }
        }
    }

    func replaceSelectionData(_ sources: [Data]) throws {
        photos = try sources.prefix(12).map { try PhotoPreparation.prepare($0) }
        answer = nil
        error = nil
    }

    func submit() {
        guard canSubmit else { return }
        requestTask?.cancel()
        answer = nil
        error = nil
        for index in photos.indices where photos[index].asset == nil {
            photos[index].error = nil
            photos[index].progress = 0
        }
        isWorking = true
        let generation = UUID()
        requestGeneration = generation
        requestTask = Task { [weak self] in
            await self?.runRequest(generation: generation)
        }
    }

    func cancel() {
        requestTask?.cancel()
        requestTask = nil
        requestGeneration = nil
        isWorking = false
        statusText = ""
    }

    func clearSelection() {
        cancel()
        selectionGeneration = UUID()
        isPreparing = false
        photos = []
        answer = nil
        error = nil
    }

    func dismissError() {
        error = nil
    }

    func image(for assetID: String) -> UIImage? {
        photos.first(where: { $0.asset?.id == assetID })?.image
    }

    private func runRequest(generation: UUID) async {
        defer {
            if requestGeneration == generation {
                isWorking = false
                statusText = ""
                requestTask = nil
                requestGeneration = nil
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
                            self?.setProgress(fraction, for: photoID, generation: generation)
                        }
                    }
                    guard requestGeneration == generation else { return }
                    guard let current = photos.firstIndex(where: { $0.id == photoID }) else {
                        continue
                    }
                    photos[current].asset = asset
                    photos[current].progress = 1
                    photos[current].error = nil
                } catch let apiError as APIError {
                    if requestGeneration == generation,
                        let current = photos.firstIndex(where: { $0.id == photoID })
                    {
                        photos[current].error = apiError
                    }
                    throw apiError
                }
            }

            try Task.checkCancellation()
            statusText = "正在生成带引用的回答"
            let allAssetIDs = photos.compactMap(\.asset?.id)
            guard allAssetIDs.count == photos.count else { throw APIError.invalidResponse }
            var seenAssetIDs: Set<String> = []
            let assetIDs = allAssetIDs.filter { seenAssetIDs.insert($0).inserted }
            let request = QARequest(
                question: question.trimmingCharacters(in: .whitespacesAndNewlines),
                assetIds: assetIDs
            )
            let body = try APIJSON.encoder().encode(request)
            let endpoint = Endpoint<QAResponse>(method: .post, path: "/api/v1/qa", body: body)
            answer = try await client.send(endpoint)
        } catch let apiError as APIError {
            if apiError != .cancelled, requestGeneration == generation {
                error = apiError
            }
        } catch is CancellationError {
            return
        } catch {
            if requestGeneration == generation {
                self.error = .transport(error.localizedDescription)
            }
        }
    }

    private func setProgress(_ progress: Double, for photoID: UUID, generation: UUID) {
        guard requestGeneration == generation else { return }
        guard let index = photos.firstIndex(where: { $0.id == photoID }) else { return }
        photos[index].progress = min(1, max(0, progress))
    }

}

struct QuestionView: View {
    @StateObject private var viewModel: QuestionViewModel
    @State private var pickerItems: [PhotosPickerItem] = []
    @State private var selectedCitation: Citation?
    @FocusState private var isQuestionFocused: Bool

    init(environment: AppEnvironment) {
        let client = URLSessionAPIClient(
            baseURL: environment.apiBaseURL,
            timeout: environment.requestTimeout
        )
        _viewModel = StateObject(wrappedValue: QuestionViewModel(client: client))
    }

    var body: some View {
        let pickerTitle = viewModel.photos.isEmpty
            ? "选择单张或多张图片"
            : "重新选择图片"
        List {
            Section("图片") {
                PhotosPicker(
                    selection: $pickerItems,
                    maxSelectionCount: 12,
                    matching: .images
                ) {
                    Label(pickerTitle, systemImage: "photo.badge.plus")
                }
                .disabled(viewModel.isWorking)

                if viewModel.isPreparing {
                    ProgressView("正在准备预览与上传文件…")
                }
                if !viewModel.photos.isEmpty {
                    photoStrip
                    Button("清除所选图片", role: .destructive) {
                        pickerItems = []
                        viewModel.clearSelection()
                    }
                    .disabled(viewModel.isWorking)
                }
            }

            Section("问题") {
                TextField("例如：这些照片里发生了什么？", text: $viewModel.question, axis: .vertical)
                    .lineLimit(2 ... 5)
                    .focused($isQuestionFocused)
                    .disabled(viewModel.isWorking)
                Button("上传并提问") {
                    isQuestionFocused = false
                    viewModel.submit()
                }
                    .disabled(!viewModel.canSubmit)
                    .accessibilityIdentifier("submit-visual-question")
            }

            if viewModel.isWorking {
                Section("进度") {
                    ProgressView(value: viewModel.overallProgress)
                    Text(viewModel.statusText).foregroundStyle(.secondary)
                    Button("取消", role: .destructive) { viewModel.cancel() }
                }
            }

            if let error = viewModel.error {
                Section {
                    ErrorCard(error: error) { viewModel.dismissError() }
                    if error.isRetryable {
                        Button("重试") { viewModel.submit() }
                            .disabled(viewModel.isWorking)
                    }
                }
            }

            if let answer = viewModel.answer {
                answerSection(answer)
            }
        }
        .navigationTitle("图片问答")
        .onChange(of: pickerItems) { _, newItems in
            Task { await viewModel.replaceSelection(newItems) }
        }
        .sheet(item: $selectedCitation) { citation in
            CitationDetailView(
                citation: citation,
                image: viewModel.image(for: citation.assetId)
            )
        }
    }

    private var photoStrip: some View {
        ScrollView(.horizontal) {
            HStack(spacing: 12) {
                ForEach(viewModel.photos) { photo in
                    VStack(alignment: .leading, spacing: 6) {
                        Image(uiImage: photo.image)
                            .resizable()
                            .scaledToFill()
                            .frame(width: 108, height: 108)
                            .clipShape(RoundedRectangle(cornerRadius: 12))
                        ProgressView(value: photo.progress)
                        if photo.asset != nil {
                            Label("已上传", systemImage: "checkmark.circle.fill")
                                .font(.caption)
                                .foregroundStyle(.green)
                        } else if photo.error != nil {
                            Label("上传失败", systemImage: "exclamationmark.circle.fill")
                                .font(.caption)
                                .foregroundStyle(.red)
                        }
                    }
                    .frame(width: 108)
                }
            }
        }
        .listRowInsets(EdgeInsets())
    }

    @ViewBuilder
    private func answerSection(_ answer: QAResponse) -> some View {
        Section("回答") {
            Text(answer.answer)
            Label("置信度：\(answer.confidence.rawValue)", systemImage: "gauge.with.dots.needle.50percent")
            if let uncertainty = answer.uncertainty, !uncertainty.isEmpty {
                Label(uncertainty, systemImage: "questionmark.circle")
                    .foregroundStyle(.secondary)
            }
        }
        Section("引用") {
            if answer.citations.isEmpty {
                Text("回答未提供图片引用。").foregroundStyle(.secondary)
            }
            ForEach(answer.citations, id: \.assetId) { citation in
                Button {
                    selectedCitation = citation
                } label: {
                    HStack(spacing: 12) {
                        if let image = viewModel.image(for: citation.assetId) {
                            Image(uiImage: image)
                                .resizable()
                                .scaledToFill()
                                .frame(width: 56, height: 56)
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        }
                        VStack(alignment: .leading, spacing: 4) {
                            Text(citation.evidence).foregroundStyle(.primary)
                            Text(citation.assetId)
                                .font(.caption.monospaced())
                                .foregroundStyle(.secondary)
                        }
                    }
                }
                .buttonStyle(.plain)
            }
        }
    }
}

private struct CitationDetailView: View {
    let citation: Citation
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
                    Text(citation.evidence)
                    Text(citation.assetId)
                        .font(.caption.monospaced())
                        .foregroundStyle(.secondary)
                }
                .padding()
            }
            .navigationTitle("引用原图")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("完成") { dismiss() }
                }
            }
        }
    }
}
