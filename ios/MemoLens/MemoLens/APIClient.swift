import Foundation

enum HTTPMethod: String, Sendable {
    case get = "GET"
    case post = "POST"
    case patch = "PATCH"
}

struct Endpoint<Response: Decodable & Sendable>: Sendable {
    let method: HTTPMethod
    let path: String
    let body: Data?

    init(method: HTTPMethod, path: String, body: Data? = nil) {
        self.method = method
        self.path = path
        self.body = body
    }
}

protocol APIClient: Sendable {
    func send<Response: Decodable & Sendable>(_ endpoint: Endpoint<Response>) async throws
        -> Response
    func uploadAsset(
        _ file: UploadFile,
        progress: @escaping @Sendable (Double) -> Void
    ) async throws -> AssetResponse
}

struct UploadFile: Equatable, Sendable {
    let data: Data
    let fileName: String
    let mediaType: String
}

struct MultipartBody: Sendable {
    let boundary: String
    let data: Data

    init(file: UploadFile, boundary: String = "MemoLens-\(UUID().uuidString)") {
        self.boundary = boundary
        let safeFileName = file.fileName
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
            .components(separatedBy: .newlines)
            .joined()
        var body = Data()
        body.append("--\(boundary)\r\n")
        body.append(
            "Content-Disposition: form-data; name=\"file\"; filename=\"\(safeFileName)\"\r\n"
        )
        body.append("Content-Type: \(file.mediaType)\r\n\r\n")
        body.append(file.data)
        body.append("\r\n--\(boundary)--\r\n")
        data = body
    }
}

private final class UploadProgressDelegate: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    let onProgress: @Sendable (Double) -> Void

    init(onProgress: @escaping @Sendable (Double) -> Void) {
        self.onProgress = onProgress
    }

    func urlSession(
        _: URLSession,
        task _: URLSessionTask,
        didSendBodyData _: Int64,
        totalBytesSent: Int64,
        totalBytesExpectedToSend: Int64
    ) {
        guard totalBytesExpectedToSend > 0 else { return }
        onProgress(min(1, Double(totalBytesSent) / Double(totalBytesExpectedToSend)))
    }
}

struct URLSessionAPIClient: APIClient {
    let baseURL: URL
    let timeout: TimeInterval
    let session: URLSession

    init(baseURL: URL, timeout: TimeInterval = 30, session: URLSession = .shared) {
        self.baseURL = baseURL
        self.timeout = timeout
        self.session = session
    }

    func send<Response: Decodable & Sendable>(_ endpoint: Endpoint<Response>) async throws
        -> Response
    {
        let relativePath = endpoint.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let url = baseURL.appendingPathComponent(relativePath)
        var request = URLRequest(url: url, timeoutInterval: timeout)
        request.httpMethod = endpoint.method.rawValue
        request.httpBody = endpoint.body
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if endpoint.body != nil {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch is CancellationError {
            throw APIError.cancelled
        } catch let error as URLError where error.code == .cancelled {
            throw APIError.cancelled
        } catch {
            throw APIError.transport(error.localizedDescription)
        }

        return try decode(data: data, response: response)
    }

    func uploadAsset(
        _ file: UploadFile,
        progress: @escaping @Sendable (Double) -> Void
    ) async throws -> AssetResponse {
        let url = baseURL.appendingPathComponent("api/v1/assets")
        let multipart = MultipartBody(file: file)
        var request = URLRequest(url: url, timeoutInterval: timeout)
        request.httpMethod = HTTPMethod.post.rawValue
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue(
            "multipart/form-data; boundary=\(multipart.boundary)",
            forHTTPHeaderField: "Content-Type"
        )
        let delegate = UploadProgressDelegate(onProgress: progress)

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.upload(
                for: request,
                from: multipart.data,
                delegate: delegate
            )
        } catch is CancellationError {
            throw APIError.cancelled
        } catch let error as URLError where error.code == .cancelled {
            throw APIError.cancelled
        } catch {
            throw APIError.transport(error.localizedDescription)
        }
        let asset: AssetResponse = try decode(data: data, response: response)
        progress(1)
        return asset
    }

    private func decode<Response: Decodable & Sendable>(
        data: Data,
        response: URLResponse
    ) throws -> Response {
        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200 ..< 300).contains(httpResponse.statusCode) else {
            if let envelope = try? APIJSON.decoder().decode(ErrorEnvelope.self, from: data) {
                throw APIError.server(
                    statusCode: httpResponse.statusCode,
                    code: envelope.code,
                    message: envelope.message,
                    retryable: envelope.retryable
                )
            }
            throw APIError.server(
                statusCode: httpResponse.statusCode,
                code: "http_\(httpResponse.statusCode)",
                message: APIError.fallbackMessage(for: httpResponse.statusCode),
                retryable: APIError.defaultRetryableStatusCodes.contains(httpResponse.statusCode)
            )
        }

        do {
            return try APIJSON.decoder().decode(Response.self, from: data)
        } catch {
            throw APIError.decoding(String(describing: error))
        }
    }
}

private extension Data {
    mutating func append(_ string: String) {
        append(contentsOf: string.utf8)
    }
}
