import Foundation

enum APIJSON {
    static func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let value = try container.decode(String.self)
            let fractional = ISO8601DateFormatter()
            fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
            if let date = fractional.date(from: value) {
                return date
            }
            let standard = ISO8601DateFormatter()
            if let date = standard.date(from: value) {
                return date
            }
            let local = DateFormatter()
            local.locale = Locale(identifier: "en_US_POSIX")
            local.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
            if let date = local.date(from: value) {
                return date
            }
            throw DecodingError.dataCorruptedError(
                in: container,
                debugDescription: "Unsupported ISO-8601 date: \(value)"
            )
        }
        return decoder
    }

    static func encoder() -> JSONEncoder {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.dateEncodingStrategy = .iso8601
        return encoder
    }
}

enum Confidence: String, Codable, Sendable {
    case high
    case medium
    case low
}

enum DiaryStyle: String, Codable, CaseIterable, Sendable {
    case natural
    case detailed
    case minimal
    case english
}

struct AssetResponse: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let sha256: String
    let originalName: String
    let mediaType: String
    let width: Int
    let height: Int
    let capturedAt: Date?
    let sizeBytes: Int
    let processingStatus: String
    let failureCode: String?
    let deduplicated: Bool
}

struct Citation: Codable, Identifiable, Equatable, Sendable {
    var id: String { assetId }
    let assetId: String
    let evidence: String
}

struct QARequest: Codable, Equatable, Sendable {
    let question: String
    let assetIds: [String]
}

struct QAResponse: Codable, Equatable, Sendable {
    let answer: String
    let confidence: Confidence
    let citations: [Citation]
    let uncertainty: String?
    let provider: String
    let model: String
    let cached: Bool
    let latencyMs: Double
}

enum SequenceBasis: String, Codable, Sendable {
    case capturedAt = "captured_at"
    case visualStateTransition = "visual_state_transition"
}

struct EventSequenceEdge: Codable, Equatable, Sendable {
    let beforeSourceId: String
    let afterSourceId: String
    let basis: SequenceBasis
    let evidence: String
}

struct EventRecord: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let startTime: Date?
    let endTime: Date?
    let sourceIds: [String]
    let placeText: String?
    let people: [String]
    let activity: String
    let visibleFacts: [String]
    let uncertainClaims: [String]
    let sequenceEdges: [EventSequenceEdge]
    let tags: [String]
    let confidence: Double
    let createdAt: Date
    let updatedAt: Date
}

struct EventExtractionRequest: Codable, Equatable, Sendable {
    let assetIds: [String]
}

struct EventExtractionResponse: Codable, Equatable, Sendable {
    let events: [EventRecord]
    let insufficientEvidence: Bool
    let uncertainty: String?
    let provider: String
    let model: String
    let promptVersion: String
    let extractionStrategy: String
    let latencyMs: Double
}

struct EventTimelineRequest: Codable, Equatable, Sendable {
    let eventIds: [String]
}

struct TimelineEvent: Codable, Identifiable, Equatable, Sendable {
    var id: String { eventIds.joined(separator: ":") }
    let eventIds: [String]
    let sourceIds: [String]
    let startTime: Date?
    let endTime: Date?
    let timelineTime: Date?
    let timeStatus: String
    let placeText: String?
    let people: [String]
    let activity: String
    let visibleFacts: [String]
    let uncertainClaims: [String]
    let sequenceEdges: [EventSequenceEdge]
    let tags: [String]
    let confidence: Double
    let mergeReasons: [String]
}

struct EventTimelineResponse: Codable, Equatable, Sendable {
    let events: [TimelineEvent]
    let inputEventCount: Int
    let outputEventCount: Int
    let mergeCount: Int
}

struct DiaryGenerateRequest: Codable, Equatable, Sendable {
    let eventIds: [String]
    let style: DiaryStyle
    let userInput: String?
}

struct DiaryRewriteRequest: Codable, Equatable, Sendable {
    let style: DiaryStyle
    let userInput: String?
}

struct DiaryEditRequest: Encodable, Equatable, Sendable {
    let title: String?
    let paragraphTexts: [String]?

    enum CodingKeys: String, CodingKey {
        case title
        case paragraphTexts = "paragraph_texts"
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        if let title {
            try container.encode(title, forKey: .title)
        } else {
            try container.encodeNil(forKey: .title)
        }
        try container.encodeIfPresent(paragraphTexts, forKey: .paragraphTexts)
    }
}

struct DiaryParagraph: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let position: Int
    let text: String
    let eventIds: [String]
    let sourceIds: [String]
}

struct DiaryConflict: Codable, Equatable, Sendable {
    let userClaim: String
    let eventIds: [String]
    let explanation: String
}

struct DiaryRecord: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let style: DiaryStyle
    let title: String?
    let body: String
    let userInput: String?
    let promptVersion: String
    let provider: String
    let model: String
    let paragraphs: [DiaryParagraph]
    let conflicts: [DiaryConflict]
    let createdAt: Date
    let updatedAt: Date
}

struct DiaryGenerationResponse: Codable, Equatable, Sendable {
    let diary: DiaryRecord
    let latencyMs: Double
}

struct MemorySearchRequest: Codable, Equatable, Sendable {
    let query: String
    let topK: Int
    let startTime: Date?
    let endTime: Date?
    let tags: [String]
    let sourceIds: [String]
    let mediaTypes: [String]
    let useVector: Bool
}

struct MemorySearchResult: Codable, Identifiable, Equatable, Sendable {
    var id: String { event.id }
    let event: EventRecord
    let searchableText: String
    let rrfScore: Double
    let keywordRank: Int?
    let vectorRank: Int?
}

struct MemorySearchResponse: Codable, Equatable, Sendable {
    let results: [MemorySearchResult]
    let query: String
    let indexedDocumentCount: Int
    let vectorBackend: String
    let vectorUsed: Bool
    let degraded: Bool
    let indexVersion: String
}

struct MemoryIndexResponse: Codable, Equatable, Sendable {
    let indexedDocumentCount: Int
    let added: Int
    let updated: Int
    let unchanged: Int
    let deleted: Int
    let embeddingModel: String
    let indexVersion: String
}

struct MemoryAnswerRequest: Codable, Equatable, Sendable {
    let question: String
    let topK: Int
}

struct MemoryAnswerCitation: Codable, Equatable, Sendable {
    let eventId: String
    let sourceIds: [String]
    let diaryIds: [String]
    let paragraphIds: [String]
    let eventTime: Date?
    let evidence: [String]
}

struct MemoryParsedFilters: Codable, Equatable, Sendable {
    let subject: String?
    let startTime: Date?
    let endTime: Date?
    let mediaTypes: [String]
    let dateConflict: Bool
}

struct MemoryAnswerResponse: Codable, Equatable, Sendable {
    let answer: String
    let confidence: Confidence
    let insufficientEvidence: Bool
    let uncertainty: String?
    let citations: [MemoryAnswerCitation]
    let parsedFilters: MemoryParsedFilters
    let retrievalQuery: String
    let candidateEventIds: [String]
    let provider: String
    let model: String
    let promptVersion: String
    let latencyMs: Double
}

struct ProviderInfo: Codable, Equatable, Sendable {
    let name: String
    let model: String
    let baseUrl: String?
    let configured: Bool
}

struct ProviderTestResponse: Codable, Equatable, Sendable {
    let ok: Bool
    let provider: String
    let model: String
    let detail: String
}

struct UsageSummary: Codable, Equatable, Sendable {
    let callCount: Int
    let cacheHits: Int
    let averageLatencyMs: Double
    let inputTokens: Int
    let outputTokens: Int
    let estimatedCostUsd: Double
}

struct HealthResponse: Codable, Equatable, Sendable {
    let status: String
    let environment: String
}
