import Foundation

struct AppEnvironment: Sendable {
    static let apiBaseURLDefaultsKey = "apiBaseURL"

    let apiBaseURL: URL
    let requestTimeout: TimeInterval

    static func validatedBaseURL(_ rawValue: String?) -> URL? {
        guard let rawValue else { return nil }
        let normalized = rawValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard
            let url = URL(string: normalized),
            let scheme = url.scheme?.lowercased(),
            ["http", "https"].contains(scheme),
            url.host != nil,
            url.user == nil,
            url.password == nil,
            url.query == nil,
            url.fragment == nil
        else { return nil }
        return url
    }

    static func current(
        bundle: Bundle = .main,
        userDefaults: UserDefaults = .standard
    ) -> AppEnvironment {
        let overrideURL = validatedBaseURL(
            userDefaults.string(forKey: apiBaseURLDefaultsKey)
        )
        let configuredURL = validatedBaseURL(
            bundle.object(forInfoDictionaryKey: "MEMOLENS_API_BASE_URL") as? String
        )
        guard let baseURL = overrideURL ?? configuredURL else {
            preconditionFailure("MEMOLENS_API_BASE_URL must be configured in the target settings")
        }
        return AppEnvironment(apiBaseURL: baseURL, requestTimeout: 30)
    }
}
