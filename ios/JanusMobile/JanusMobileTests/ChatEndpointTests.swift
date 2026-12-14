import XCTest

@testable import JanusMobile

final class ChatEndpointTests: XCTestCase {
    func testHandshakeForAHostedInstanceUnderAPrefix() throws {
        let request = try XCTUnwrap(
            ChatEndpoint.request(baseURL: "https://janus.example.com/janus", token: "jwt", conversationId: 12)
        )
        XCTAssertEqual(
            request.url?.absoluteString,
            "wss://janus.example.com/janus/ws/chat?tool_events=1&page_ui=0&conversation_id=12"
        )
        XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer jwt")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Origin"), "https://janus.example.com")
    }

    func testHandshakeForLocalDevelopmentKeepsThePortInTheOrigin() throws {
        let request = try XCTUnwrap(
            ChatEndpoint.request(baseURL: "http://localhost:8080", token: "jwt", conversationId: nil)
        )
        XCTAssertEqual(request.url?.absoluteString, "ws://localhost:8080/ws/chat?tool_events=1&page_ui=0")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Origin"), "http://localhost:8080")
    }

    func testServerErrorsShowTheDetailTheAPISends() {
        XCTAssertEqual(
            APIClient.errorMessage(from: Data(#"{"detail": "Incorrect username or password"}"#.utf8), status: 400),
            "Incorrect username or password"
        )
        XCTAssertEqual(
            APIClient.errorMessage(from: Data("<html>".utf8), status: 502),
            "The server returned an error (HTTP 502). Please try again."
        )
    }
}
