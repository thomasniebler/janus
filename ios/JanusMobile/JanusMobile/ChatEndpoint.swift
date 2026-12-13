import Foundation

/// Builds the `/ws/chat` handshake for a native client.
enum ChatEndpoint {
    /// - `tool_events=1` opts in to tool events and approval requests.
    /// - `page_ui=0` says there is no web page: no page actions, UI blocks or introspection.
    /// - `Origin` is the base URL's origin: the backend refuses a handshake
    ///   without an allowed one, and `URLSessionWebSocketTask` sends none.
    /// - The path is appended to the base URL's path, so a deployment under a prefix works.
    static func request(baseURL: String, token: String, conversationId: Int?) -> URLRequest? {
        guard var components = URLComponents(string: baseURL), let scheme = components.scheme,
              let host = components.host else {
            return nil
        }
        let origin = components.port.map { "\(scheme)://\(host):\($0)" } ?? "\(scheme)://\(host)"

        components.scheme = scheme == "https" ? "wss" : "ws"
        components.path += "/ws/chat"
        var query = [URLQueryItem(name: "tool_events", value: "1"), URLQueryItem(name: "page_ui", value: "0")]
        if let conversationId {
            query.append(URLQueryItem(name: "conversation_id", value: String(conversationId)))
        }
        components.queryItems = query

        guard let url = components.url else {
            return nil
        }
        var request = URLRequest(url: url)
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        request.setValue(origin, forHTTPHeaderField: "Origin")
        return request
    }
}
