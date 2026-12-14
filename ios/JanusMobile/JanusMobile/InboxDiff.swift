import Foundation

/// Decides which inbox items are new since the last poll, so each is announced once.
enum InboxDiff {
    static let seenKey = "janus.inbox.seenItems"

    /// Items of `current` not in `seen`. With no baseline yet (`seen == nil`) nothing is new:
    /// the first poll after sign-in must not announce everything that was already waiting.
    static func newItems(current: [InboxItem], seen: Set<String>?) -> [InboxItem] {
        guard let seen else {
            return []
        }
        return current.filter { !seen.contains($0.id) }
    }

    static func loadSeen(from defaults: UserDefaults = .standard) -> Set<String>? {
        defaults.stringArray(forKey: seenKey).map(Set.init)
    }

    /// Stores the open items as the new baseline; closed items drop out, so the set stays small.
    static func saveSeen(_ items: [InboxItem], to defaults: UserDefaults = .standard) {
        defaults.set(items.map(\.id).sorted(), forKey: seenKey)
    }

    static func clearSeen(in defaults: UserDefaults = .standard) {
        defaults.removeObject(forKey: seenKey)
    }
}
