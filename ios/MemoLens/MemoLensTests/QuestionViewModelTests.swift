import UIKit
import XCTest
@testable import MemoLens

private actor RetryQuestionAPIClient: APIClient {
    private var uploadCount = 0
    private var questionCount = 0

    func uploadAsset(
        _ file: UploadFile,
        progress: @escaping @Sendable (Double) -> Void
    ) async throws -> AssetResponse {
        uploadCount += 1
        progress(0.5)
        if uploadCount == 2 {
            throw APIError.server(
                statusCode: 503,
                code: "provider_unavailable",
                message: "模型服务暂时不可用",
                retryable: true
            )
        }
        progress(1)
        return AssetResponse(
            id: "asset_\(uploadCount)",
            sha256: "hash_\(uploadCount)",
            originalName: file.fileName,
            mediaType: file.mediaType,
            width: 16,
            height: 16,
            capturedAt: nil,
            sizeBytes: file.data.count,
            processingStatus: "processed",
            failureCode: nil,
            deduplicated: false
        )
    }

    func send<Response: Decodable & Sendable>(_ endpoint: Endpoint<Response>) async throws
        -> Response
    {
        questionCount += 1
        let request = try XCTUnwrap(endpoint.body)
        let qaRequest = try APIJSON.decoder().decode(QARequest.self, from: request)
        let response = QAResponse(
            answer: "共看到 \(qaRequest.assetIds.count) 张图片。",
            confidence: .high,
            citations: qaRequest.assetIds.map {
                Citation(assetId: $0, evidence: "对应图片可见内容")
            },
            uncertainty: nil,
            provider: "mock",
            model: "mock-test",
            cached: false,
            latencyMs: 1
        )
        return try XCTUnwrap(response as? Response)
    }

    func counts() -> (uploads: Int, questions: Int) {
        (uploadCount, questionCount)
    }
}

final class QuestionViewModelTests: XCTestCase {
    @MainActor
    func testRetryReusesSuccessfullyUploadedAssetsBeforeQA() async throws {
        let client = RetryQuestionAPIClient()
        let viewModel = QuestionViewModel(client: client)
        let imageData = try makePNG()
        try viewModel.replaceSelectionData([imageData, imageData])
        viewModel.question = "这些图片里有什么？"

        viewModel.submit()
        await waitUntilIdle(viewModel)

        var counts = await client.counts()
        XCTAssertEqual(counts.uploads, 2)
        XCTAssertEqual(counts.questions, 0)
        XCTAssertNotNil(viewModel.photos[0].asset)
        XCTAssertNil(viewModel.photos[1].asset)
        XCTAssertEqual(viewModel.error?.isRetryable, true)

        viewModel.submit()
        await waitUntilIdle(viewModel)

        counts = await client.counts()
        XCTAssertEqual(counts.uploads, 3)
        XCTAssertEqual(counts.questions, 1)
        XCTAssertEqual(viewModel.answer?.citations.count, 2)
        XCTAssertEqual(viewModel.overallProgress, 1)
    }

    @MainActor
    private func makePNG() throws -> Data {
        let image = UIGraphicsImageRenderer(size: CGSize(width: 16, height: 16)).image { context in
            UIColor.systemIndigo.setFill()
            context.fill(CGRect(x: 0, y: 0, width: 16, height: 16))
        }
        return try XCTUnwrap(image.pngData())
    }

    @MainActor
    private func waitUntilIdle(_ viewModel: QuestionViewModel) async {
        for _ in 0 ..< 100 where viewModel.isWorking {
            try? await Task.sleep(for: .milliseconds(10))
        }
        XCTAssertFalse(viewModel.isWorking)
    }
}
