import SwiftUI

@MainActor
final class SettingsViewModel: ObservableObject {
    @Published private(set) var providers: [ProviderInfo] = []
    @Published private(set) var usage: UsageSummary?
    @Published private(set) var testResult: ProviderTestResponse?
    @Published private(set) var error: APIError?
    @Published private(set) var isLoading = false
    @Published private(set) var isTesting = false

    private let client: any APIClient

    init(client: any APIClient) {
        self.client = client
    }

    func load() async {
        guard !isLoading else { return }
        isLoading = true
        error = nil
        defer { isLoading = false }
        do {
            let providerEndpoint = Endpoint<[ProviderInfo]>(
                method: .get,
                path: "/api/v1/providers"
            )
            providers = try await client.send(providerEndpoint)
            let usageEndpoint = Endpoint<UsageSummary>(
                method: .get,
                path: "/api/v1/usage/summary"
            )
            usage = try await client.send(usageEndpoint)
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }

    func testProvider() async {
        guard !isTesting else { return }
        isTesting = true
        testResult = nil
        error = nil
        defer { isTesting = false }
        do {
            testResult = try await client.send(
                Endpoint<ProviderTestResponse>(method: .post, path: "/api/v1/providers/test")
            )
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }

    func dismissError() {
        error = nil
    }
}

struct SettingsView: View {
    let environment: AppEnvironment
    @StateObject private var viewModel: SettingsViewModel
    @AppStorage(AppEnvironment.apiBaseURLDefaultsKey) private var savedBaseURL = ""
    @AppStorage(PhotoQuality.defaultsKey) private var photoQualityRaw = PhotoQuality.balanced.rawValue
    @AppStorage("monthlyBudgetUSD") private var monthlyBudgetUSD = 5.0
    @State private var draftBaseURL: String
    @State private var saveMessage: String?

    init(environment: AppEnvironment) {
        self.environment = environment
        _draftBaseURL = State(initialValue: environment.apiBaseURL.absoluteString)
        _viewModel = StateObject(
            wrappedValue: SettingsViewModel(
                client: URLSessionAPIClient(
                    baseURL: environment.apiBaseURL,
                    timeout: environment.requestTimeout
                )
            )
        )
    }

    private var photoQuality: Binding<PhotoQuality> {
        Binding(
            get: { PhotoQuality(rawValue: photoQualityRaw) ?? .balanced },
            set: { photoQualityRaw = $0.rawValue }
        )
    }

    var body: some View {
        Form {
            Section("服务地址") {
                TextField("API Base URL", text: $draftBaseURL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                Button("保存服务地址") { saveBaseURL() }
                    .disabled(AppEnvironment.validatedBaseURL(draftBaseURL) == nil)
                    .accessibilityIdentifier("save-api-base-url")
                if AppEnvironment.validatedBaseURL(draftBaseURL) == nil {
                    Text("请输入不含账号密码的 http/https 地址。")
                        .font(.caption)
                        .foregroundStyle(.red)
                } else {
                    Text(saveMessage ?? "保存后重启应用，所有 API 请求将使用新地址。")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Section("Provider 与模型") {
                if viewModel.isLoading {
                    ProgressView("读取服务端配置…")
                }
                ForEach(viewModel.providers, id: \.name) { provider in
                    LabeledContent("Provider", value: provider.name)
                    LabeledContent("模型", value: provider.model)
                    LabeledContent("配置状态", value: provider.configured ? "已配置" : "未配置")
                    if let baseURL = provider.baseUrl {
                        LabeledContent("模型网关", value: baseURL)
                    }
                }
                Button {
                    Task { await viewModel.testProvider() }
                } label: {
                    if viewModel.isTesting {
                        ProgressView()
                    } else {
                        Label("测试 Provider 连接", systemImage: "network")
                    }
                }
                .disabled(viewModel.isTesting || viewModel.providers.isEmpty)
                .accessibilityIdentifier("test-provider")
                if let result = viewModel.testResult {
                    Label(
                        "连接成功：\(result.provider) / \(result.model)",
                        systemImage: "checkmark.circle.fill"
                    )
                    .foregroundStyle(.green)
                }
                Text("Provider、模型和 API Key 由后端环境配置。当前 iOS 请求链路不接收 BYOK，因此客户端不保存 Key；若未来加入 BYOK，只能进入 Keychain。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("图片质量") {
                Picker("上传质量", selection: photoQuality) {
                    ForEach(PhotoQuality.allCases) { quality in
                        Text(quality.title).tag(quality)
                    }
                }
                ForEach(PhotoQuality.allCases) { quality in
                    if quality == photoQuality.wrappedValue {
                        Text(quality.detail)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
                Text("设置会在下一次选择图片时应用；EXIF 拍摄时间继续保留，GPS 不复制。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("预算") {
                TextField(
                    "月预算（USD）",
                    value: $monthlyBudgetUSD,
                    format: .number.precision(.fractionLength(2))
                )
                .keyboardType(.decimalPad)
                if let usage = viewModel.usage {
                    LabeledContent("累计模型调用", value: "\(usage.callCount)")
                    LabeledContent("缓存命中", value: "\(usage.cacheHits)")
                    LabeledContent(
                        "已估算成本",
                        value: usage.estimatedCostUsd.formatted(
                            .currency(code: "USD").precision(.fractionLength(4))
                        )
                    )
                    ProgressView(
                        value: min(usage.estimatedCostUsd, max(monthlyBudgetUSD, 0)),
                        total: max(monthlyBudgetUSD, 0.01)
                    )
                    if monthlyBudgetUSD > 0, usage.estimatedCostUsd > monthlyBudgetUSD {
                        Label("已超过本地预算提醒值", systemImage: "exclamationmark.triangle")
                            .foregroundStyle(.orange)
                    }
                }
                Text("预算是本地提醒阈值，不会伪装成服务端硬限流。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            if let error = viewModel.error {
                Section {
                    ErrorCard(error: error) { viewModel.dismissError() }
                }
            }
        }
        .navigationTitle("设置")
        .task { await viewModel.load() }
    }

    private func saveBaseURL() {
        guard let validated = AppEnvironment.validatedBaseURL(draftBaseURL) else {
            saveMessage = nil
            return
        }
        savedBaseURL = validated.absoluteString
        draftBaseURL = validated.absoluteString
        saveMessage = "已保存，重启应用后生效。"
    }
}

@MainActor
final class MemoryViewModel: ObservableObject {
    @Published var query = ""
    @Published private(set) var recentEvents: [EventRecord] = []
    @Published private(set) var searchResults: [EventRecord]?
    @Published private(set) var indexStatus: MemoryIndexResponse?
    @Published private(set) var error: APIError?
    @Published private(set) var isLoading = false
    @Published private(set) var isSearching = false

    let client: any APIClient

    init(client: any APIClient) {
        self.client = client
    }

    var displayedEvents: [EventRecord] {
        searchResults ?? recentEvents
    }

    func load() async {
        guard !isLoading else { return }
        isLoading = true
        error = nil
        defer { isLoading = false }
        do {
            recentEvents = try await client.send(
                Endpoint<[EventRecord]>(method: .get, path: "/api/v1/memory/events")
            )
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }

    func search() async {
        let normalized = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !normalized.isEmpty else {
            searchResults = nil
            return
        }
        guard !isSearching else { return }
        isSearching = true
        error = nil
        defer { isSearching = false }
        do {
            let request = MemorySearchRequest(
                query: normalized,
                topK: 20,
                startTime: nil,
                endTime: nil,
                tags: [],
                sourceIds: [],
                mediaTypes: [],
                useVector: true
            )
            let response: MemorySearchResponse = try await client.send(
                Endpoint(
                    method: .post,
                    path: "/api/v1/memory/search",
                    body: try APIJSON.encoder().encode(request)
                )
            )
            searchResults = response.results.map(\.event)
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }

    func rebuildIndex() async {
        guard !isLoading, !isSearching else { return }
        isLoading = true
        error = nil
        defer { isLoading = false }
        do {
            indexStatus = try await client.send(
                Endpoint<MemoryIndexResponse>(
                    method: .post,
                    path: "/api/v1/memory/index/rebuild"
                )
            )
            if !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                isLoading = false
                await search()
            }
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }

    func dismissError() {
        error = nil
    }
}

struct MemoryView: View {
    @StateObject private var viewModel: MemoryViewModel

    init(environment: AppEnvironment) {
        _viewModel = StateObject(
            wrappedValue: MemoryViewModel(
                client: URLSessionAPIClient(
                    baseURL: environment.apiBaseURL,
                    timeout: environment.requestTimeout
                )
            )
        )
    }

    var body: some View {
        List {
            if let index = viewModel.indexStatus {
                Section {
                    Label(
                        "索引已更新：\(index.indexedDocumentCount) 条 Event",
                        systemImage: "checkmark.circle"
                    )
                    .font(.caption)
                    .foregroundStyle(.secondary)
                }
            }
            if viewModel.isLoading || viewModel.isSearching {
                Section { ProgressView(viewModel.isSearching ? "搜索历史事件…" : "加载历史事件…") }
            }
            if let error = viewModel.error {
                Section { ErrorCard(error: error) { viewModel.dismissError() } }
            }
            if viewModel.displayedEvents.isEmpty, !viewModel.isLoading, !viewModel.isSearching {
                Section {
                    ContentUnavailableView(
                        viewModel.searchResults == nil ? "还没有历史事件" : "没有匹配结果",
                        systemImage: "clock.arrow.circlepath",
                        description: Text(
                            viewModel.searchResults == nil
                                ? "先在日记页生成 Event，再回到这里浏览。"
                                : "换一个关键词，或清空搜索查看日期列表。"
                        )
                    )
                }
            }
            ForEach(groupedEvents) { group in
                Section(group.title) {
                    ForEach(group.events) { event in
                        NavigationLink {
                            MemoryEventDetailView(event: event, client: viewModel.client)
                        } label: {
                            VStack(alignment: .leading, spacing: 5) {
                                Text(event.activity).font(.headline)
                                Text(event.visibleFacts.prefix(2).joined(separator: "；"))
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                                    .lineLimit(2)
                                Label("\(event.sourceIds.count) 个来源", systemImage: "photo.stack")
                                    .font(.caption)
                            }
                            .padding(.vertical, 3)
                        }
                    }
                }
            }
        }
        .navigationTitle("记忆")
        .searchable(text: $viewModel.query, prompt: "搜索历史事件")
        .onSubmit(of: .search) { Task { await viewModel.search() } }
        .onChange(of: viewModel.query) { _, value in
            if value.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                Task { await viewModel.search() }
            }
        }
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button {
                    Task { await viewModel.rebuildIndex() }
                } label: {
                    Label("更新索引", systemImage: "arrow.clockwise")
                }
                .disabled(viewModel.isLoading || viewModel.isSearching)
                .accessibilityIdentifier("rebuild-memory-index")
            }
        }
        .task { await viewModel.load() }
    }

    private var groupedEvents: [MemoryDayGroup] {
        let calendar = Calendar.current
        let groups = Dictionary(grouping: viewModel.displayedEvents) { event in
            calendar.startOfDay(for: event.startTime ?? event.createdAt)
        }
        return groups.map { date, events in
            MemoryDayGroup(
                date: date,
                events: events.sorted {
                    ($0.startTime ?? $0.createdAt) > ($1.startTime ?? $1.createdAt)
                }
            )
        }
        .sorted { $0.date > $1.date }
    }
}

private struct MemoryDayGroup: Identifiable {
    let date: Date
    let events: [EventRecord]
    var id: Date { date }
    var title: String { date.formatted(date: .long, time: .omitted) }
}

@MainActor
private final class MemorySourceViewModel: ObservableObject {
    @Published private(set) var assets: [AssetResponse] = []
    @Published private(set) var error: APIError?
    @Published private(set) var isLoading = false
    private let client: any APIClient

    init(client: any APIClient) {
        self.client = client
    }

    func load(sourceIDs: [String]) async {
        guard assets.isEmpty, !isLoading else { return }
        isLoading = true
        defer { isLoading = false }
        do {
            var loaded: [AssetResponse] = []
            for sourceID in sourceIDs {
                let asset: AssetResponse = try await client.send(
                    Endpoint(method: .get, path: "/api/v1/assets/\(sourceID)")
                )
                loaded.append(asset)
            }
            assets = loaded
        } catch let apiError as APIError {
            error = apiError
        } catch {
            self.error = .transport(error.localizedDescription)
        }
    }
}

private struct MemoryEventDetailView: View {
    let event: EventRecord
    @StateObject private var sourceViewModel: MemorySourceViewModel

    init(event: EventRecord, client: any APIClient) {
        self.event = event
        _sourceViewModel = StateObject(wrappedValue: MemorySourceViewModel(client: client))
    }

    var body: some View {
        List {
            Section("Event") {
                Text(event.activity).font(.headline)
                if let time = event.startTime {
                    LabeledContent("时间", value: time.formatted(date: .long, time: .shortened))
                } else {
                    LabeledContent("时间", value: "未确认")
                }
                if let place = event.placeText {
                    LabeledContent("地点", value: place)
                }
                ForEach(event.visibleFacts, id: \.self) { fact in
                    Label(fact, systemImage: "checkmark.circle")
                }
                ForEach(event.uncertainClaims, id: \.self) { claim in
                    Label(claim, systemImage: "questionmark.circle")
                        .foregroundStyle(.orange)
                }
            }
            Section("来源") {
                if sourceViewModel.isLoading {
                    ProgressView("读取来源元数据…")
                }
                ForEach(sourceViewModel.assets) { asset in
                    NavigationLink {
                        MemoryAssetDetailView(asset: asset)
                    } label: {
                        VStack(alignment: .leading, spacing: 4) {
                            Text(asset.originalName)
                            Text("\(asset.width)×\(asset.height) · \(asset.mediaType)")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
                if let error = sourceViewModel.error {
                    Text(error.localizedDescription).foregroundStyle(.red)
                }
            }
        }
        .navigationTitle("事件详情")
        .task { await sourceViewModel.load(sourceIDs: event.sourceIds) }
    }
}

private struct MemoryAssetDetailView: View {
    let asset: AssetResponse

    var body: some View {
        Form {
            Section("素材来源") {
                LabeledContent("文件名", value: asset.originalName)
                LabeledContent("类型", value: asset.mediaType)
                LabeledContent("尺寸", value: "\(asset.width)×\(asset.height)")
                LabeledContent("大小", value: ByteCountFormatter.string(fromByteCount: Int64(asset.sizeBytes), countStyle: .file))
                LabeledContent("处理状态", value: asset.processingStatus)
                if let capturedAt = asset.capturedAt {
                    LabeledContent(
                        "拍摄时间",
                        value: capturedAt.formatted(date: .long, time: .shortened)
                    )
                }
            }
            Section("可追溯标识") {
                Text(asset.id).font(.caption.monospaced()).textSelection(.enabled)
                Text(asset.sha256).font(.caption2.monospaced()).textSelection(.enabled)
            }
            Section {
                Text("当前后端只提供受控的来源元数据接口，未公开原始文件下载路由；这里不伪造远端缩略图。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .navigationTitle("来源详情")
    }
}
