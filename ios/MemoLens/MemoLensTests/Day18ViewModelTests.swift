import UIKit
import XCTest
@testable import MemoLens

private actor Day18APIClient: APIClient {
    let providerError: APIError?
    private(set) var paths: [String] = []
    private let event: EventRecord

    init(providerError: APIError? = nil) {
        self.providerError = providerError
        event = EventRecord(
            id: "evt_day18",
            startTime: Date(timeIntervalSince1970: 1_752_566_400),
            endTime: nil,
            sourceIds: ["asset_day18"],
            placeText: "测试地点",
            people: [],
            activity: "整理上传的多张素材",
            visibleFacts: ["本次输入包含 3 张可读取素材"],
            uncertainClaims: [],
            sequenceEdges: [],
            tags: ["mock"],
            confidence: 0.8,
            createdAt: Date(timeIntervalSince1970: 1_752_566_400),
            updatedAt: Date(timeIntervalSince1970: 1_752_566_400)
        )
    }

    func send<Response: Decodable & Sendable>(_ endpoint: Endpoint<Response>) async throws
        -> Response
    {
        paths.append(endpoint.path)
        let value: Any
        switch endpoint.path {
        case "/api/v1/providers":
            value = [ProviderInfo(
                name: "mock",
                model: "mock-minicpm-v",
                baseUrl: nil,
                configured: true
            )]
        case "/api/v1/usage/summary":
            value = UsageSummary(
                callCount: 4,
                cacheHits: 1,
                averageLatencyMs: 12,
                inputTokens: 100,
                outputTokens: 40,
                estimatedCostUsd: 0.012
            )
        case "/api/v1/providers/test":
            if let providerError { throw providerError }
            value = ProviderTestResponse(
                ok: true,
                provider: "mock",
                model: "mock-minicpm-v",
                detail: "connection ok"
            )
        case "/api/v1/memory/events":
            value = [event]
        case "/api/v1/memory/index/rebuild":
            value = MemoryIndexResponse(
                indexedDocumentCount: 1,
                added: 1,
                updated: 0,
                unchanged: 0,
                deleted: 0,
                embeddingModel: "hashing_multilingual_v1",
                indexVersion: "day18"
            )
        case "/api/v1/memory/search":
            let body = try XCTUnwrap(endpoint.body)
            let request = try APIJSON.decoder().decode(MemorySearchRequest.self, from: body)
            XCTAssertEqual(request.query, "多张素材")
            value = MemorySearchResponse(
                results: [MemorySearchResult(
                    event: event,
                    searchableText: "活动: 整理上传的多张素材",
                    rrfScore: 0.02,
                    keywordRank: 1,
                    vectorRank: 1
                )],
                query: request.query,
                indexedDocumentCount: 1,
                vectorBackend: "python_cosine",
                vectorUsed: true,
                degraded: false,
                indexVersion: "day18"
            )
        default:
            throw APIError.invalidResponse
        }
        guard let response = value as? Response else { throw APIError.invalidResponse }
        return response
    }

    func uploadAsset(
        _: UploadFile,
        progress _: @escaping @Sendable (Double) -> Void
    ) async throws -> AssetResponse {
        throw APIError.invalidResponse
    }
}

final class Day18ViewModelTests: XCTestCase {
    @MainActor
    func testSettingsLoadsServerProviderUsageAndTestsConnection() async {
        let client = Day18APIClient()
        let viewModel = SettingsViewModel(client: client)

        await viewModel.load()
        await viewModel.testProvider()

        XCTAssertEqual(viewModel.providers.first?.model, "mock-minicpm-v")
        XCTAssertEqual(viewModel.usage?.callCount, 4)
        XCTAssertEqual(viewModel.usage?.estimatedCostUsd, 0.012)
        XCTAssertEqual(viewModel.testResult?.ok, true)
        XCTAssertNil(viewModel.error)
    }

    @MainActor
    func testProviderAuthFailureIsRecognizedWithoutLeakingKey() async {
        let expected = APIError.server(
            statusCode: 502,
            code: "provider_auth_failed",
            message: "模型服务鉴权失败",
            retryable: false
        )
        let viewModel = SettingsViewModel(client: Day18APIClient(providerError: expected))

        await viewModel.load()
        await viewModel.testProvider()

        XCTAssertEqual(viewModel.error, expected)
        XCTAssertNil(viewModel.testResult)
        XCTAssertFalse(viewModel.error?.localizedDescription.contains("secret") ?? true)
    }

    @MainActor
    func testMemoryBrowseRebuildAndSearchUsePersistedEvents() async {
        let client = Day18APIClient()
        let viewModel = MemoryViewModel(client: client)

        await viewModel.load()
        XCTAssertEqual(viewModel.recentEvents.map(\.id), ["evt_day18"])

        await viewModel.rebuildIndex()
        XCTAssertEqual(viewModel.indexStatus?.indexedDocumentCount, 1)

        viewModel.query = " 多张素材 "
        await viewModel.search()
        XCTAssertEqual(viewModel.searchResults?.map(\.id), ["evt_day18"])

        viewModel.query = ""
        await viewModel.search()
        XCTAssertNil(viewModel.searchResults)
    }

    @MainActor
    func testPhotoQualityIsPersistedAndChangesRealUploadDimensions() throws {
        let suiteName = "MemoLens.Day18.\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suiteName))
        defer { defaults.removePersistentDomain(forName: suiteName) }
        defaults.set(PhotoQuality.economical.rawValue, forKey: PhotoQuality.defaultsKey)
        XCTAssertEqual(PhotoQuality.current(userDefaults: defaults), .economical)

        let sourceImage = UIGraphicsImageRenderer(size: CGSize(width: 2000, height: 1000)).image {
            context in
            UIColor.systemIndigo.setFill()
            context.fill(CGRect(x: 0, y: 0, width: 2000, height: 1000))
        }
        let source = try XCTUnwrap(sourceImage.jpegData(compressionQuality: 1))
        let economical = try PhotoPreparation.prepare(source, quality: .economical)
        let high = try PhotoPreparation.prepare(source, quality: .high)

        XCTAssertEqual(economical.image.size, CGSize(width: 1280, height: 640))
        XCTAssertEqual(high.image.size, CGSize(width: 4096, height: 2048))
        XCTAssertLessThan(economical.upload.data.count, high.upload.data.count)
    }

    @MainActor
    func testLiveDay18ProviderMemorySearchAndSourceMetadata() async throws {
        let environment = ProcessInfo.processInfo.environment
        guard environment["MEMOLENS_RUN_LIVE_API_TESTS"] == "1" else {
            throw XCTSkip("Set MEMOLENS_RUN_LIVE_API_TESTS=1 for the local FastAPI integration")
        }
        let rawURL = environment["MEMOLENS_LIVE_API_URL"] ?? "http://127.0.0.1:18080"
        let baseURL = try XCTUnwrap(URL(string: rawURL))
        let client = URLSessionAPIClient(baseURL: baseURL, timeout: 10)

        var assets: [AssetResponse] = []
        for (index, color) in [UIColor.systemBlue, .systemGreen, .systemOrange].enumerated() {
            let image = UIGraphicsImageRenderer(size: CGSize(width: 48, height: 32)).image {
                context in
                color.setFill()
                context.fill(CGRect(x: 0, y: 0, width: 48, height: 32))
            }
            let file = UploadFile(
                data: try XCTUnwrap(image.jpegData(compressionQuality: 0.85)),
                fileName: "day18-\(index).jpg",
                mediaType: "image/jpeg"
            )
            assets.append(try await client.uploadAsset(file) { _ in })
        }
        let extractionRequest = EventExtractionRequest(assetIds: assets.map(\.id))
        let extraction: EventExtractionResponse = try await client.send(
            Endpoint(
                method: .post,
                path: "/api/v1/events/extract",
                body: try APIJSON.encoder().encode(extractionRequest)
            )
        )
        XCTAssertEqual(extraction.events.first?.sourceIds.count, 3)

        let settings = SettingsViewModel(client: client)
        await settings.load()
        await settings.testProvider()
        XCTAssertEqual(settings.providers.first?.name, "mock")
        XCTAssertEqual(settings.testResult?.ok, true)

        let memory = MemoryViewModel(client: client)
        await memory.load()
        XCTAssertTrue(memory.recentEvents.contains { $0.id == extraction.events[0].id })
        await memory.rebuildIndex()
        memory.query = "多张素材"
        await memory.search()
        let event = try XCTUnwrap(
            memory.searchResults?.first { $0.id == extraction.events[0].id }
        )
        XCTAssertEqual(Set(event.sourceIds), Set(assets.map(\.id)))

        let source: AssetResponse = try await client.send(
            Endpoint(method: .get, path: "/api/v1/assets/\(event.sourceIds[0])")
        )
        XCTAssertEqual(source.processingStatus, "processed")
        XCTAssertTrue(source.originalName.hasPrefix("day18-"))
    }
}
