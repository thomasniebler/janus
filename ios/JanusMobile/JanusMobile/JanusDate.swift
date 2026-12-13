import Foundation

/// Parses the timestamps the Janus API returns and formats them for display.
///
/// The API sends ISO 8601 with or without fractional seconds, and with or
/// without a UTC offset; a timestamp without an offset is stored UTC.
enum JanusDate {
    static func parse(_ value: String) -> Date? {
        var text = value.trimmingCharacters(in: .whitespaces).replacingOccurrences(of: " ", with: "T")
        if text.isEmpty {
            return nil
        }
        if !hasOffset(text) {
            text += "Z"
        }
        let withFraction = ISO8601DateFormatter()
        withFraction.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = withFraction.date(from: text) {
            return date
        }
        let plain = ISO8601DateFormatter()
        plain.formatOptions = [.withInternetDateTime]
        return plain.date(from: text)
    }

    /// "5 min. ago"-style text, or the raw value when it cannot be parsed.
    static func relative(_ value: String, now: Date = Date()) -> String {
        guard let date = parse(value) else {
            return value
        }
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: date, relativeTo: now)
    }

    /// A short local time such as "14:30", or the raw value when it cannot be parsed.
    static func time(_ value: String) -> String {
        guard let date = parse(value) else {
            return value
        }
        let formatter = DateFormatter()
        formatter.dateStyle = .none
        formatter.timeStyle = .short
        return formatter.string(from: date)
    }

    private static func hasOffset(_ text: String) -> Bool {
        if text.hasSuffix("Z") || text.hasSuffix("z") {
            return true
        }
        // An offset is "+hh:mm" or "-hh:mm" after the time part.
        guard let timeStart = text.firstIndex(of: "T") else {
            return false
        }
        return text[timeStart...].contains(where: { $0 == "+" || $0 == "-" })
    }
}
