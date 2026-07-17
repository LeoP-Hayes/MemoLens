import Foundation
import UIKit
import XCTest
@testable import MemoLens

final class MockURLProtocol: URLProtocol, @unchecked Sendable {
    nonisolated(unsafe) static var handler: ((URLRequest) throws -> (HTTPURLResponse, Data))?

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        guard let handler = Self.handler else {
            client?.urlProtocol(self, didFailWithError: URLError(.badServerResponse))
            return
        }
        do {
            let (response, data) = try handler(request)
            client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch {
            client?.urlProtocol(self, didFailWithError: error)
        }
    }

    override func stopLoading() {}
}

final class APIClientTests: XCTestCase {
    private func makeClient() -> URLSessionAPIClient {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [MockURLProtocol.self]
        return URLSessionAPIClient(
            baseURL: URL(string: "http://127.0.0.1:8000")!,
            timeout: 2,
            session: URLSession(configuration: configuration)
        )
    }

    override func tearDown() {
        MockURLProtocol.handler = nil
        super.tearDown()
    }

    func testDecodesSuccessfulMockNetworkResponse() async throws {
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.url?.path, "/api/v1/qa")
            let data = Data(
                """
                {"answer":"Mock 回答","confidence":"low","citations":[],"uncertainty":"Mock",\
                "provider":"mock","model":"mock-test","cached":false,"latency_ms":1.0}
                """.utf8
            )
            return (
                HTTPURLResponse(
                    url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil
                )!,
                data
            )
        }
        let endpoint = Endpoint<QAResponse>(method: .post, path: "/api/v1/qa")

        let response = try await makeClient().send(endpoint)

        XCTAssertEqual(response.answer, "Mock 回答")
        XCTAssertEqual(response.provider, "mock")
    }

    func testMapsBackendErrorEnvelopeAndRetryability() async {
        MockURLProtocol.handler = { request in
            let data = Data(
                """
                {"code":"provider_unavailable","message":"模型服务暂时不可用",\
                "retryable":true}
                """.utf8
            )
            return (
                HTTPURLResponse(
                    url: request.url!, statusCode: 503, httpVersion: nil, headerFields: nil
                )!,
                data
            )
        }
        let endpoint = Endpoint<QAResponse>(method: .post, path: "/api/v1/qa")

        do {
            _ = try await makeClient().send(endpoint)
            XCTFail("Expected APIError.server")
        } catch let error as APIError {
            XCTAssertEqual(
                error,
                .server(
                    statusCode: 503,
                    code: "provider_unavailable",
                    message: "模型服务暂时不可用",
                    retryable: true
                )
            )
        } catch {
            XCTFail("Unexpected error: \(error)")
        }
    }

    func testProviderTestRecognizesWrongKeyErrorContract() async {
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.url?.path, "/api/v1/providers/test")
            let data = Data(
                """
                {"code":"provider_auth_failed",\
                "message":"模型服务鉴权失败",\
                "retryable":false}
                """.utf8
            )
            return (
                HTTPURLResponse(
                    url: request.url!, statusCode: 502, httpVersion: nil, headerFields: nil
                )!,
                data
            )
        }

        do {
            let _: ProviderTestResponse = try await makeClient().send(
                Endpoint(method: .post, path: "/api/v1/providers/test")
            )
            XCTFail("Expected provider_auth_failed")
        } catch let error as APIError {
            XCTAssertEqual(
                error,
                .server(
                    statusCode: 502,
                    code: "provider_auth_failed",
                    message: "模型服务鉴权失败",
                    retryable: false
                )
            )
        } catch {
            XCTFail("Unexpected error: \(error)")
        }
    }

    func testUploadsMultipartAssetAndReportsCompletion() async throws {
        MockURLProtocol.handler = { request in
            XCTAssertEqual(request.httpMethod, "POST")
            XCTAssertEqual(request.url?.path, "/api/v1/assets")
            let contentType = try XCTUnwrap(request.value(forHTTPHeaderField: "Content-Type"))
            XCTAssertTrue(contentType.hasPrefix("multipart/form-data; boundary="))
            let data = Data(
                """
                {"id":"asset_1","sha256":"abc","original_name":"sample.jpg",\
                "media_type":"image/jpeg","width":32,"height":24,"captured_at":null,\
                "size_bytes":12,"processing_status":"processed","failure_code":null,\
                "deduplicated":false}
                """.utf8
            )
            return (
                HTTPURLResponse(
                    url: request.url!, statusCode: 201, httpVersion: nil, headerFields: nil
                )!,
                data
            )
        }
        nonisolated(unsafe) var progressValues: [Double] = []

        let asset = try await makeClient().uploadAsset(
            UploadFile(
                data: Data("jpeg-payload".utf8),
                fileName: "sample.jpg",
                mediaType: "image/jpeg"
            )
        ) { progress in
            progressValues.append(progress)
        }

        XCTAssertEqual(asset.id, "asset_1")
        XCTAssertEqual(progressValues.last, 1)
    }

    func testMultipartBodyUsesBackendFileFieldContract() {
        let body = MultipartBody(
            file: UploadFile(
                data: Data("jpeg-payload".utf8),
                fileName: "sample.jpg",
                mediaType: "image/jpeg"
            ),
            boundary: "test-boundary"
        )
        let bodyText = String(decoding: body.data, as: UTF8.self)

        XCTAssertEqual(body.boundary, "test-boundary")
        XCTAssertTrue(bodyText.hasPrefix("--test-boundary\r\n"))
        XCTAssertTrue(bodyText.contains("name=\"file\"; filename=\"sample.jpg\""))
        XCTAssertTrue(bodyText.contains("Content-Type: image/jpeg"))
        XCTAssertTrue(bodyText.contains("jpeg-payload"))
        XCTAssertTrue(bodyText.hasSuffix("\r\n--test-boundary--\r\n"))
    }

    func testMultipartBodyEscapesHeaderBreakingFilenameCharacters() {
        let body = MultipartBody(
            file: UploadFile(
                data: Data("payload".utf8),
                fileName: "unsafe\r\n\"name.jpg",
                mediaType: "image/jpeg"
            ),
            boundary: "test-boundary"
        )
        let bodyText = String(decoding: body.data, as: UTF8.self)

        XCTAssertTrue(bodyText.contains("filename=\"unsafe\\\"name.jpg\""))
        XCTAssertFalse(bodyText.contains("unsafe\r\n"))
    }

    func testMapsUnstructuredDay16ErrorsToActionableMessages() async {
        MockURLProtocol.handler = { request in
            (
                HTTPURLResponse(
                    url: request.url!, statusCode: 413, httpVersion: nil, headerFields: nil
                )!,
                Data()
            )
        }

        do {
            _ = try await makeClient().uploadAsset(
                UploadFile(data: Data([0x01]), fileName: "large.jpg", mediaType: "image/jpeg")
            ) { _ in }
            XCTFail("Expected APIError.server")
        } catch let error as APIError {
            XCTAssertEqual(
                error,
                .server(
                    statusCode: 413,
                    code: "http_413",
                    message: "图片过大，请选择尺寸更小的图片。",
                    retryable: false
                )
            )
        } catch {
            XCTFail("Unexpected error: \(error)")
        }
    }

    func testDay16GatewayFallbackStatusesHaveStableRetrySemantics() {
        XCTAssertEqual(APIError.fallbackMessage(for: 415), "图片格式不受支持，请使用 JPEG、PNG 或 WEBP。")
        XCTAssertEqual(APIError.fallbackMessage(for: 429), "请求过于频繁，请稍后重试。")
        XCTAssertEqual(APIError.fallbackMessage(for: 502), "模型返回了无效响应，请重试。")
        XCTAssertEqual(APIError.fallbackMessage(for: 503), "模型服务暂时不可用。")
        XCTAssertEqual(APIError.fallbackMessage(for: 504), "模型响应超时，请稍后重试。")
        XCTAssertEqual(APIError.defaultRetryableStatusCodes, [429, 502, 503, 504])
        XCTAssertFalse(APIError.defaultRetryableStatusCodes.contains(413))
        XCTAssertFalse(APIError.defaultRetryableStatusCodes.contains(415))
    }

    @MainActor
    func testLiveMockBackendUploadsMultipleImagesAndReturnsCitations() async throws {
        let environment = ProcessInfo.processInfo.environment
        guard environment["MEMOLENS_RUN_LIVE_API_TESTS"] == "1" else {
            throw XCTSkip("Set MEMOLENS_RUN_LIVE_API_TESTS=1 for the local FastAPI integration")
        }
        let rawURL = environment["MEMOLENS_LIVE_API_URL"] ?? "http://127.0.0.1:18080"
        let baseURL = try XCTUnwrap(URL(string: rawURL))
        let client = URLSessionAPIClient(baseURL: baseURL, timeout: 10)
        let files = try [UIColor.systemIndigo, UIColor.systemOrange].enumerated().map {
            index, color in
            let image = UIGraphicsImageRenderer(size: CGSize(width: 32, height: 24)).image {
                context in
                color.setFill()
                context.fill(CGRect(x: 0, y: 0, width: 32, height: 24))
            }
            return UploadFile(
                data: try XCTUnwrap(image.jpegData(compressionQuality: 0.9)),
                fileName: "integration-\(index).jpg",
                mediaType: "image/jpeg"
            )
        }
        var assets: [AssetResponse] = []
        for file in files {
            assets.append(try await client.uploadAsset(file) { _ in })
        }
        let singleRequest = QARequest(
            question: "这张测试图片里有什么？",
            assetIds: [assets[0].id]
        )
        let singleResponse: QAResponse = try await client.send(
            Endpoint(
                method: .post,
                path: "/api/v1/qa",
                body: try APIJSON.encoder().encode(singleRequest)
            )
        )
        XCTAssertEqual(singleResponse.citations.map(\.assetId), [assets[0].id])

        let request = QARequest(
            question: "这两张测试图片里有什么？",
            assetIds: assets.map(\.id)
        )
        let endpoint = Endpoint<QAResponse>(
            method: .post,
            path: "/api/v1/qa",
            body: try APIJSON.encoder().encode(request)
        )

        let response = try await client.send(endpoint)

        XCTAssertEqual(Set(response.citations.map(\.assetId)), Set(assets.map(\.id)))
        XCTAssertEqual(response.provider, "mock")
        XCTAssertFalse(response.answer.isEmpty)
    }
}
