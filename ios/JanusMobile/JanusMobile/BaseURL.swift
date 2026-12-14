import Foundation

/// The Janus API base URL: its validation, normalization and stored value.
///
/// Plain functions over `UserDefaults`, so the background inbox refresh can
/// read the URL without the UI's `AppSettings` object.
enum BaseURL {
    static let defaultsKey = "janus.apiBaseURL"
    static let defaultValue = "http://localhost:8080"

    /// `https://` for any host; `http://` only for this machine, so credentials
    /// never travel in clear text to a remote host.
    static func isValid(_ value: String) -> Bool {
        guard !value.isEmpty, let url = URL(string: value), let scheme = url.scheme?.lowercased() else {
            return false
        }
        guard let host = url.host?.lowercased(), !host.isEmpty else {
            return false
        }
        if scheme == "https" {
            return true
        }
        if scheme != "http" {
            return false
        }
        return host == "localhost" || host == "127.0.0.1" || host == "::1" || host == "[::1]"
    }

    /// The trimmed URL without a trailing slash, or `nil` when it is not valid.
    static func normalize(_ value: String) -> String? {
        let trimmed = value.trimmingCharacters(in: .whitespacesAndNewlines)
        guard isValid(trimmed) else {
            return nil
        }
        return trimmed.hasSuffix("/") ? String(trimmed.dropLast()) : trimmed
    }

    static func stored(in defaults: UserDefaults = .standard) -> String? {
        normalize(defaults.string(forKey: defaultsKey) ?? defaultValue)
    }
}
