import XCTest

final class MemoLensUITests: XCTestCase {
    @MainActor
    func testNavigationAndDay16ToDay18EntryPresentation() {
        let app = XCUIApplication()
        app.launch()

        XCTAssertTrue(app.staticTexts["把照片变成可追溯的记忆"].waitForExistence(timeout: 5))

        app.tabBars.buttons["问答"].tap()
        XCTAssertTrue(app.navigationBars["图片问答"].exists)
        XCTAssertTrue(app.buttons["选择单张或多张图片"].exists)
        XCTAssertTrue(app.textFields["例如：这些照片里发生了什么？"].exists)
        XCTAssertFalse(app.buttons["上传并提问"].isEnabled)

        app.tabBars.buttons["日记"].tap()
        XCTAssertTrue(app.navigationBars["智能日记"].exists)
        XCTAssertTrue(app.buttons["选择 3～8 张图片"].exists)
        XCTAssertTrue(app.textFields["可选：补充当时的感受或背景"].exists)
        XCTAssertFalse(app.buttons["生成日记"].isEnabled)

        app.tabBars.buttons["记忆"].tap()
        XCTAssertTrue(app.navigationBars["记忆"].exists)
        XCTAssertTrue(app.buttons["rebuild-memory-index"].exists)

        app.tabBars.buttons["设置"].tap()
        XCTAssertTrue(app.navigationBars["设置"].exists)
        XCTAssertTrue(app.textFields["API Base URL"].exists)
        XCTAssertTrue(app.buttons["save-api-base-url"].exists)
        app.buttons["save-api-base-url"].tap()
        XCTAssertTrue(app.staticTexts["已保存，重启应用后生效。"].exists)
    }

    @MainActor
    func testDay21SyntheticPhotosPickerQuestionAndDiaryCandidate() throws {
        guard ProcessInfo.processInfo.environment["MEMOLENS_RUN_CANDIDATE_DEMO"] == "1" else {
            throw XCTSkip("Run with MemoLensCandidateDemo after importing synthetic media")
        }

        let app = XCUIApplication()
        app.launch()
        XCTAssertTrue(app.staticTexts["把照片变成可追溯的记忆"].waitForExistence(timeout: 5))

        app.tabBars.buttons["问答"].tap()
        selectPhotos(in: app, pickerButton: "选择单张或多张图片", count: 1)
        XCTAssertTrue(app.buttons["清除所选图片"].waitForExistence(timeout: 10))
        let question = app.textFields["例如：这些照片里发生了什么？"]
        question.tap()
        question.typeText("这张公开合成卡片记录了什么？")
        XCTAssertTrue(app.keyboards.firstMatch.exists)
        app.buttons["submit-visual-question"].tap()
        XCTAssertFalse(app.keyboards.firstMatch.waitForExistence(timeout: 3))
        let mockAnswer = app.staticTexts.matching(
            NSPredicate(format: "label BEGINSWITH %@", "Mock 回答：")
        ).firstMatch
        XCTAssertTrue(mockAnswer.waitForExistence(timeout: 20))
        XCTAssertTrue(app.staticTexts["引用"].exists)

        app.tabBars.buttons["日记"].tap()
        selectPhotos(in: app, pickerButton: "选择 3～8 张图片", count: 3)
        XCTAssertTrue(app.staticTexts["已选择 3/8 张；至少需要 3 张。"].waitForExistence(timeout: 15))
        app.buttons["generate-diary"].tap()
        XCTAssertTrue(app.staticTexts["整理上传的多张素材"].waitForExistence(timeout: 25))
        let editableDiary = app.staticTexts["可编辑日记"]
        for _ in 0 ..< 6 where !editableDiary.exists {
            app.swipeUp()
        }
        XCTAssertTrue(editableDiary.waitForExistence(timeout: 5))
        XCTAssertTrue(app.buttons["save-diary"].exists)
        XCTAssertTrue(app.staticTexts.matching(
            NSPredicate(format: "label CONTAINS %@", "mock-day21-ui")
        ).firstMatch.exists)
    }

    @MainActor
    private func selectPhotos(in app: XCUIApplication, pickerButton: String, count: Int) {
        app.buttons[pickerButton].tap()
        // The iOS 26 PhotosPicker exposes its grid items as Images. Querying
        // collection-view cells also matches the host SwiftUI form behind the
        // system sheet, so keep this scoped to the Photos grid identifier.
        let thumbnails = app.images.matching(identifier: "PXGGridLayout-Info")
        XCTAssertTrue(thumbnails.firstMatch.waitForExistence(timeout: 10))
        XCTAssertGreaterThanOrEqual(thumbnails.count, count)
        for index in 0 ..< count {
            let thumbnail = thumbnails.element(boundBy: index)
            let frame = thumbnail.frame
            XCTAssertFalse(frame.isEmpty)
            // iOS 26 exposes the Photos grid item as an Image but can still
            // mark that Image as not hittable. Keep the semantic grid query,
            // then tap the corresponding point in the active application.
            let appFrame = app.frame
            XCTAssertGreaterThan(appFrame.width, 0)
            XCTAssertGreaterThan(appFrame.height, 0)
            let point = app.coordinate(
                withNormalizedOffset: CGVector(
                    dx: (frame.midX - appFrame.minX) / appFrame.width,
                    dy: (frame.midY - appFrame.minY) / appFrame.height
                )
            )
            point.tap()
        }
        let completionButton = app.buttons.matching(
            NSPredicate(
                format: "label == %@ OR label == %@ OR label == %@ OR label == %@",
                "Done",
                "完成",
                "Add",
                "添加"
            )
        ).firstMatch
        XCTAssertTrue(completionButton.waitForExistence(timeout: 5))
        completionButton.tap()
    }
}
