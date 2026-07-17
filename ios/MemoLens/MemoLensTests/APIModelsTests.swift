import XCTest
@testable import MemoLens

final class APIModelsTests: XCTestCase {
    func testAppEnvironmentRejectsUnsafeBaseURLs() {
        XCTAssertNil(AppEnvironment.validatedBaseURL("file:///tmp/memolens"))
        XCTAssertNil(AppEnvironment.validatedBaseURL("https://user:secret@example.com/v1"))
        XCTAssertNil(AppEnvironment.validatedBaseURL("https://example.com/v1?token=secret"))
        XCTAssertNil(AppEnvironment.validatedBaseURL("https://example.com/v1#fragment"))
        XCTAssertEqual(
            AppEnvironment.validatedBaseURL(" https://example.com/v1 ")?.absoluteString,
            "https://example.com/v1"
        )
    }

    func testDecodesQAResponseUsingBackendSnakeCaseContract() throws {
        let data = Data(
            """
            {
              "answer": "杯中可见咖啡",
              "confidence": "medium",
              "citations": [{"asset_id": "asset_1", "evidence": "杯中有深色液体"}],
              "uncertainty": null,
              "provider": "mock",
              "model": "mock-test",
              "cached": false,
              "latency_ms": 12.5
            }
            """.utf8
        )

        let response = try APIJSON.decoder().decode(QAResponse.self, from: data)

        XCTAssertEqual(response.answer, "杯中可见咖啡")
        XCTAssertEqual(response.confidence, .medium)
        XCTAssertEqual(response.citations.first?.assetId, "asset_1")
        XCTAssertEqual(response.latencyMs, 12.5)
    }

    func testDecodesEventDatesAndSequenceEdges() throws {
        let data = Data(
            """
            {
              "id": "evt_1",
              "start_time": null,
              "end_time": null,
              "source_ids": ["asset_1", "asset_2"],
              "place_text": null,
              "people": [],
              "activity": "记录饮品变化",
              "visible_facts": ["状态一", "状态二"],
              "uncertain_claims": [],
              "sequence_edges": [{
                "before_source_id": "asset_1",
                "after_source_id": "asset_2",
                "basis": "captured_at",
                "evidence": "captured_at 08:00 < 08:05"
              }],
              "tags": ["饮品"],
              "confidence": 0.9,
              "created_at": "2026-07-15T08:00:00.123456Z",
              "updated_at": "2026-07-15T08:00:01Z"
            }
            """.utf8
        )

        let event = try APIJSON.decoder().decode(EventRecord.self, from: data)

        XCTAssertEqual(event.sourceIds.count, 2)
        XCTAssertEqual(event.sequenceEdges.first?.basis, .capturedAt)
        XCTAssertEqual(event.sequenceEdges.first?.afterSourceId, "asset_2")
    }

    func testEncodesRequestWithBackendSnakeCaseKeys() throws {
        let request = QARequest(question: "看到了什么？", assetIds: ["asset_1"])
        let data = try APIJSON.encoder().encode(request)
        let object = try XCTUnwrap(
            JSONSerialization.jsonObject(with: data) as? [String: Any]
        )

        XCTAssertEqual(object["question"] as? String, "看到了什么？")
        XCTAssertEqual(object["asset_ids"] as? [String], ["asset_1"])
        XCTAssertNil(object["assetIds"])
    }

    func testDecodesDiaryWithOptionalTitleAndParagraphPosition() throws {
        let data = Data(
            """
            {
              "diary": {
                "id": "diary_1",
                "style": "natural",
                "title": null,
                "body": "一段有来源的记录。",
                "user_input": null,
                "prompt_version": "diary_natural_v2",
                "provider": "mock",
                "model": "mock-test",
                "paragraphs": [{
                  "id": "paragraph_1",
                  "position": 0,
                  "text": "一段有来源的记录。",
                  "event_ids": ["evt_1"],
                  "source_ids": ["asset_1"]
                }],
                "conflicts": [],
                "created_at": "2026-07-15T08:00:00Z",
                "updated_at": "2026-07-15T08:00:00Z"
              },
              "latency_ms": 2.0
            }
            """.utf8
        )

        let response = try APIJSON.decoder().decode(DiaryGenerationResponse.self, from: data)

        XCTAssertNil(response.diary.title)
        XCTAssertEqual(response.diary.paragraphs.first?.position, 0)
        XCTAssertEqual(response.diary.paragraphs.first?.sourceIds, ["asset_1"])
    }

    func testDiaryEditEncodesExplicitNullTitleAndSnakeCaseParagraphs() throws {
        let request = DiaryEditRequest(title: nil, paragraphTexts: ["编辑后的正文"])
        let data = try APIJSON.encoder().encode(request)
        let object = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])

        XCTAssertTrue(object["title"] is NSNull)
        XCTAssertEqual(object["paragraph_texts"] as? [String], ["编辑后的正文"])
        XCTAssertNil(object["paragraphTexts"])
    }
}
