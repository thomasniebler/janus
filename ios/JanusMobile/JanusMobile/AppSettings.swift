import Combine
import Foundation

@MainActor
final class AppSettings: ObservableObject {
    @Published var apiBaseURL: String {
        didSet {
            UserDefaults.standard.set(apiBaseURL, forKey: BaseURL.defaultsKey)
        }
    }

    init() {
        apiBaseURL = UserDefaults.standard.string(forKey: BaseURL.defaultsKey) ?? BaseURL.defaultValue
    }

    nonisolated static func isValidBaseURL(_ value: String) -> Bool {
        BaseURL.isValid(value)
    }
}
