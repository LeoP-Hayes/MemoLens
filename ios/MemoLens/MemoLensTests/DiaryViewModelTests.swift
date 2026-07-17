import ImageIO
import UIKit
import UniformTypeIdentifiers
import XCTest
@testable import MemoLens

private actor RetryDiaryAPIClient: APIClient {
    private var uploadCount = 0
    private var extractCount = 0
    private var timelineCount = 0
    private var diaryCount = 0
    private var saveCount = 0
    private var sourceIDs: [String] = []
    private var lastStyle: DiaryStyle = .natural
    private var lastUserInput: String?

    func uploadAsset(
        _ file: UploadFile,
        progress: @escaping @Sendable (Double) -> Void
    ) async throws -> AssetResponse {
        uploadCount += 1
        progress(1)
        return AssetResponse(
            id: "asset_diary_\(uploadCount)",
            sha256: "hash_diary_\(uploadCount)",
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
        switch endpoint.path {
        case "/api/v1/events/extract":
            extractCount += 1
            let request = try APIJSON.decoder().decode(
                EventExtractionRequest.self,
                from: try XCTUnwrap(endpoint.body)
            )
            sourceIDs = request.assetIds
            return try cast(
                EventExtractionResponse(
                    events: [makeEvent()],
                    insufficientEvidence: false,
                    uncertainty: nil,
                    provider: "mock",
                    model: "mock-test",
                    promptVersion: "event_extraction_v7",
                    extractionStrategy: "direct_event",
                    latencyMs: 1
                )
            )
        case "/api/v1/events/timeline":
            timelineCount += 1
            return try cast(
                EventTimelineResponse(
                    events: [
                        TimelineEvent(
                            eventIds: ["evt_diary_1"],
                            sourceIds: sourceIDs,
                            startTime: nil,
                            endTime: nil,
                            timelineTime: nil,
                            timeStatus: "unknown",
                            placeText: nil,
                            people: [],
                            activity: "整理八张测试素材",
                            visibleFacts: ["输入包含八张素材"],
                            uncertainClaims: [],
                            sequenceEdges: [],
                            tags: ["测试"],
                            confidence: 0,
                            mergeReasons: []
                        )
                    ],
                    inputEventCount: 1,
                    outputEventCount: 1,
                    mergeCount: 0
                )
            )
        case "/api/v1/diaries/generate":
            diaryCount += 1
            let request = try APIJSON.decoder().decode(
                DiaryGenerateRequest.self,
                from: try XCTUnwrap(endpoint.body)
            )
            lastStyle = request.style
            lastUserInput = request.userInput
            if diaryCount == 1 {
                throw APIError.server(
                    statusCode: 503,
                    code: "provider_unavailable",
                    message: "模型服务暂时不可用",
                    retryable: true
                )
            }
            return try cast(DiaryGenerationResponse(diary: makeDiary(), latencyMs: 1))
        case "/api/v1/diaries/diary_test":
            saveCount += 1
            let object = try XCTUnwrap(
                JSONSerialization.jsonObject(with: try XCTUnwrap(endpoint.body))
                    as? [String: Any]
            )
            let title = object["title"] as? String
            let paragraphs = try XCTUnwrap(object["paragraph_texts"] as? [String])
            return try cast(makeDiary(title: title, paragraphText: paragraphs[0]))
        default:
            throw APIError.validation("Unexpected endpoint: \(endpoint.path)")
        }
    }

    func counts() -> (uploads: Int, extracts: Int, timelines: Int, diaries: Int, saves: Int) {
        (uploadCount, extractCount, timelineCount, diaryCount, saveCount)
    }

    func lastGeneration() -> (style: DiaryStyle, userInput: String?) {
        (lastStyle, lastUserInput)
    }

    private func makeEvent() -> EventRecord {
        EventRecord(
            id: "evt_diary_1",
            startTime: nil,
            endTime: nil,
            sourceIds: sourceIDs,
            placeText: nil,
            people: [],
            activity: "整理八张测试素材",
            visibleFacts: ["输入包含八张素材"],
            uncertainClaims: [],
            sequenceEdges: [],
            tags: ["测试"],
            confidence: 0,
            createdAt: Date(timeIntervalSince1970: 1),
            updatedAt: Date(timeIntervalSince1970: 1)
        )
    }

    private func makeDiary(
        title: String? = "测试日记",
        paragraphText: String = "这是一段带八张素材引用的日记。"
    ) -> DiaryRecord {
        DiaryRecord(
            id: "diary_test",
            style: lastStyle,
            title: title,
            body: paragraphText,
            userInput: lastUserInput,
            promptVersion: "diary_\(lastStyle.rawValue)_v2",
            provider: "mock",
            model: "mock-test",
            paragraphs: [
                DiaryParagraph(
                    id: "paragraph_test",
                    position: 0,
                    text: paragraphText,
                    eventIds: ["evt_diary_1"],
                    sourceIds: sourceIDs
                )
            ],
            conflicts: [],
            createdAt: Date(timeIntervalSince1970: 1),
            updatedAt: Date(timeIntervalSince1970: 2)
        )
    }

    private func cast<Response: Decodable & Sendable, Value>(_ value: Value) throws -> Response {
        try XCTUnwrap(value as? Response)
    }
}

final class DiaryViewModelTests: XCTestCase {
    @MainActor
    func testPhotoPreparationPreservesCaptureTimeButDropsGPS() throws {
        let source = try makeJPEG(
            color: .systemTeal,
            capturedAt: "2026:07:15 09:30:00",
            includeGPS: true
        )

        let prepared = try PhotoPreparation.prepare(source)
        let imageSource = try XCTUnwrap(
            CGImageSourceCreateWithData(prepared.upload.data as CFData, nil)
        )
        let properties = try XCTUnwrap(
            CGImageSourceCopyPropertiesAtIndex(imageSource, 0, nil) as? [CFString: Any]
        )
        let exif = try XCTUnwrap(
            properties[kCGImagePropertyExifDictionary] as? [CFString: Any]
        )

        XCTAssertEqual(
            exif[kCGImagePropertyExifDateTimeOriginal] as? String,
            "2026:07:15 09:30:00"
        )
        XCTAssertNil(properties[kCGImagePropertyGPSDictionary])
    }

    @MainActor
    func testRetryResumesAtDiaryStageThenSavesEdits() async throws {
        let client = RetryDiaryAPIClient()
        let viewModel = DiaryViewModel(client: client)
        let imageData = try makeJPEG(color: .systemIndigo)
        try viewModel.replaceSelectionData(Array(repeating: imageData, count: 8))
        viewModel.style = .minimal
        viewModel.userInput = "补充信息"

        viewModel.generate()
        await waitUntilIdle(viewModel)

        var counts = await client.counts()
        XCTAssertEqual(counts.uploads, 8)
        XCTAssertEqual(counts.extracts, 1)
        XCTAssertEqual(counts.timelines, 1)
        XCTAssertEqual(counts.diaries, 1)
        XCTAssertNil(viewModel.diary)
        XCTAssertEqual(viewModel.failedOperation, .generation)

        viewModel.retry()
        await waitUntilIdle(viewModel)

        counts = await client.counts()
        XCTAssertEqual(counts.uploads, 8)
        XCTAssertEqual(counts.extracts, 1)
        XCTAssertEqual(counts.timelines, 1)
        XCTAssertEqual(counts.diaries, 2)
        XCTAssertEqual(viewModel.diary?.paragraphs.first?.sourceIds.count, 8)
        XCTAssertEqual(viewModel.diary?.style, .minimal)
        var generation = await client.lastGeneration()
        XCTAssertEqual(generation.style, .minimal)
        XCTAssertEqual(generation.userInput, "补充信息")

        viewModel.draftTitle = "编辑后的标题"
        viewModel.draftParagraphTexts[0] = "编辑后的正文"
        viewModel.saveEdits()
        await waitUntilSaved(viewModel)

        counts = await client.counts()
        XCTAssertEqual(counts.saves, 1)
        XCTAssertEqual(viewModel.diary?.title, "编辑后的标题")
        XCTAssertEqual(viewModel.diary?.paragraphs.first?.text, "编辑后的正文")

        viewModel.style = .english
        viewModel.userInput = "new context"
        viewModel.generate()
        await waitUntilIdle(viewModel)

        counts = await client.counts()
        XCTAssertEqual(counts.uploads, 8)
        XCTAssertEqual(counts.extracts, 1)
        XCTAssertEqual(counts.timelines, 1)
        XCTAssertEqual(counts.diaries, 3)
        XCTAssertEqual(viewModel.diary?.style, .english)
        generation = await client.lastGeneration()
        XCTAssertEqual(generation.style, .english)
        XCTAssertEqual(generation.userInput, "new context")
    }

    @MainActor
    func testLiveMockBackendGeneratesAndEditsDiaryFromEightImages() async throws {
        let environment = ProcessInfo.processInfo.environment
        guard environment["MEMOLENS_RUN_LIVE_API_TESTS"] == "1" else {
            throw XCTSkip("Run with MemoLensLiveIntegration and local FastAPI")
        }
        let rawURL = environment["MEMOLENS_LIVE_API_URL"] ?? "http://127.0.0.1:18080"
        let client = URLSessionAPIClient(baseURL: try XCTUnwrap(URL(string: rawURL)), timeout: 15)
        let viewModel = DiaryViewModel(client: client)
        let images = try (0 ..< 8).map { index in
            try makeJPEG(
                color: UIColor(
                    hue: CGFloat(index) / 8,
                    saturation: 0.8,
                    brightness: 0.9,
                    alpha: 1
                ),
                capturedAt: String(format: "2026:07:15 10:%02d:00", index)
            )
        }
        try viewModel.replaceSelectionData(images)
        viewModel.style = .natural
        viewModel.userInput = "这是一组 Day 17 合成测试素材"

        viewModel.generate()
        await waitUntilIdle(viewModel, attempts: 1_000)

        XCTAssertNil(viewModel.error)
        XCTAssertEqual(viewModel.photos.compactMap(\.asset).count, 8)
        XCTAssertEqual(viewModel.photos.compactMap(\.asset?.capturedAt).count, 8)
        XCTAssertEqual(viewModel.timeline?.events.first?.sourceIds.count, 8)
        XCTAssertEqual(viewModel.timeline?.events.first?.timeStatus, "asset_exif")
        XCTAssertNotNil(viewModel.timeline?.events.first?.timelineTime)
        XCTAssertEqual(viewModel.diary?.paragraphs.first?.sourceIds.count, 8)

        viewModel.draftTitle = "Day 17 已编辑"
        viewModel.draftParagraphTexts[0] = "保存后的合成测试日记正文。"
        viewModel.saveEdits()
        await waitUntilSaved(viewModel, attempts: 1_000)

        XCTAssertNil(viewModel.error)
        XCTAssertEqual(viewModel.diary?.title, "Day 17 已编辑")
        XCTAssertEqual(viewModel.diary?.paragraphs.first?.text, "保存后的合成测试日记正文。")
    }

    @MainActor
    private func makeJPEG(
        color: UIColor,
        capturedAt: String? = nil,
        includeGPS: Bool = false
    ) throws -> Data {
        let image = UIGraphicsImageRenderer(size: CGSize(width: 32, height: 24)).image { context in
            color.setFill()
            context.fill(CGRect(x: 0, y: 0, width: 32, height: 24))
        }
        let output = NSMutableData()
        let destination = try XCTUnwrap(
            CGImageDestinationCreateWithData(
                output,
                UTType.jpeg.identifier as CFString,
                1,
                nil
            )
        )
        var properties: [CFString: Any] = [
            kCGImageDestinationLossyCompressionQuality: 0.9
        ]
        if let capturedAt {
            properties[kCGImagePropertyExifDictionary] = [
                kCGImagePropertyExifDateTimeOriginal: capturedAt
            ]
        }
        if includeGPS {
            properties[kCGImagePropertyGPSDictionary] = [
                kCGImagePropertyGPSLatitude: 31.2,
                kCGImagePropertyGPSLatitudeRef: "N",
                kCGImagePropertyGPSLongitude: 121.5,
                kCGImagePropertyGPSLongitudeRef: "E",
            ]
        }
        CGImageDestinationAddImage(
            destination,
            try XCTUnwrap(image.cgImage),
            properties as CFDictionary
        )
        XCTAssertTrue(CGImageDestinationFinalize(destination))
        return output as Data
    }

    @MainActor
    private func waitUntilIdle(_ viewModel: DiaryViewModel, attempts: Int = 200) async {
        for _ in 0 ..< attempts where viewModel.isWorking {
            try? await Task.sleep(for: .milliseconds(10))
        }
        XCTAssertFalse(viewModel.isWorking)
    }

    @MainActor
    private func waitUntilSaved(_ viewModel: DiaryViewModel, attempts: Int = 200) async {
        for _ in 0 ..< attempts where viewModel.isSaving {
            try? await Task.sleep(for: .milliseconds(10))
        }
        XCTAssertFalse(viewModel.isSaving)
    }
}
