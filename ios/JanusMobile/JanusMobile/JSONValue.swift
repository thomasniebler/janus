import Foundation

/// Any JSON value, for payloads whose shape the server does not fix (tool arguments).
enum JSONValue: Decodable, Equatable {
    case null
    case bool(Bool)
    case number(Double)
    case string(String)
    case array([JSONValue])
    case object([String: JSONValue])

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self = .null
        } else if let value = try? container.decode(Bool.self) {
            self = .bool(value)
        } else if let value = try? container.decode(Double.self) {
            self = .number(value)
        } else if let value = try? container.decode(String.self) {
            self = .string(value)
        } else if let value = try? container.decode([JSONValue].self) {
            self = .array(value)
        } else {
            self = .object(try container.decode([String: JSONValue].self))
        }
    }

    /// A short single-line form for a list row or an approval card.
    var summary: String {
        switch self {
        case .null:
            return "null"
        case let .bool(value):
            return value ? "true" : "false"
        case let .number(value):
            return value == value.rounded() && abs(value) < 1e15 ? String(Int64(value)) : String(value)
        case let .string(value):
            return value
        case let .array(values):
            return "[" + values.map(\.summary).joined(separator: ", ") + "]"
        case let .object(fields):
            return fields.keys.sorted().map { "\($0): \(fields[$0]?.summary ?? "")" }.joined(separator: ", ")
        }
    }

    /// The top-level fields as sorted `(name, value)` lines; a non-object is one unnamed line.
    var lines: [(name: String, value: String)] {
        if case let .object(fields) = self {
            return fields.keys.sorted().map { (name: $0, value: fields[$0]?.summary ?? "") }
        }
        if case .null = self {
            return []
        }
        return [(name: "", value: summary)]
    }
}
