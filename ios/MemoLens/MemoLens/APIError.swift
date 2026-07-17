import Foundation

struct ErrorEnvelope: Codable, Equatable, Sendable {
    let code: String
    let message: String
    let retryable: Bool
}

enum APIError: Error, Equatable, LocalizedError, Sendable {
    case invalidResponse
    case server(statusCode: Int, code: String, message: String, retryable: Bool)
    case decoding(String)
    case transport(String)
    case invalidImage
    case validation(String)
    case cancelled

    static let defaultRetryableStatusCodes: Set<Int> = [429, 502, 503, 504]

    static func fallbackMessage(for statusCode: Int) -> String {
        switch statusCode {
        case 413:
            "图片过大，请选择尺寸更小的图片。"
        case 415:
            "图片格式不受支持，请使用 JPEG、PNG 或 WEBP。"
        case 429:
            "请求过于频繁，请稍后重试。"
        case 502:
            "模型返回了无效响应，请重试。"
        case 503:
            "模型服务暂时不可用。"
        case 504:
            "模型响应超时，请稍后重试。"
        default:
            HTTPURLResponse.localizedString(forStatusCode: statusCode)
        }
    }

    var isRetryable: Bool {
        switch self {
        case let .server(_, _, _, retryable): retryable
        case .transport: true
        case .invalidResponse, .decoding, .invalidImage, .validation, .cancelled: false
        }
    }

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            "服务器返回了无法识别的响应。"
        case let .server(_, _, message, retryable):
            retryable ? "\(message) 可以稍后重试。" : message
        case .decoding:
            "响应格式与客户端版本不兼容。"
        case let .transport(message):
            "网络请求失败：\(message)"
        case .invalidImage:
            "无法读取所选图片，请重新选择 JPEG、PNG、WEBP 或系统照片。"
        case let .validation(message):
            message
        case .cancelled:
            "请求已取消。"
        }
    }
}
