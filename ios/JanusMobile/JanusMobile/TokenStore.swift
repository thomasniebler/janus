import Foundation
import Security

/// Keychain-backed storage for the app's two credentials.
///
/// - `session`: the JWT the backend issues on login. Every REST call and the
///   chat socket send it as `Authorization: Bearer`; the app keeps no cookies.
/// - `device`: a device token (`jdt_...`) that only reads and acts on the
///   inbox. It outlives the session JWT, so background polling keeps working.
enum TokenStore {
    enum Kind: String {
        case session = "accessToken"
        case device = "deviceToken"
    }

    private static let service = "dev.janus.mobile"
    private static let deviceTokenIdKey = "janus.deviceTokenId"

    private static func baseQuery(_ kind: Kind) -> [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: kind.rawValue,
        ]
    }

    static func save(_ token: String, kind: Kind = .session) {
        guard let data = token.data(using: .utf8) else { return }
        SecItemDelete(baseQuery(kind) as CFDictionary)
        var attributes = baseQuery(kind)
        attributes[kSecValueData as String] = data
        // Readable in the background after the first unlock, which the inbox refresh needs.
        attributes[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
        SecItemAdd(attributes as CFDictionary, nil)
    }

    static func load(kind: Kind = .session) -> String? {
        var query = baseQuery(kind)
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne

        var result: AnyObject?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        guard status == errSecSuccess, let data = result as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    static func clear(kind: Kind) {
        SecItemDelete(baseQuery(kind) as CFDictionary)
        if kind == .device {
            UserDefaults.standard.removeObject(forKey: deviceTokenIdKey)
        }
    }

    static func clearAll() {
        clear(kind: .session)
        clear(kind: .device)
    }

    /// The server-side id of the stored device token, needed to revoke it on sign-out.
    static var deviceTokenId: Int? {
        get { UserDefaults.standard.object(forKey: deviceTokenIdKey) as? Int }
        set { UserDefaults.standard.set(newValue, forKey: deviceTokenIdKey) }
    }
}
