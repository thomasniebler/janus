import XCTest

@testable import JanusMobile

final class InboxDiffTests: XCTestCase {
    private func item(_ kind: String, _ id: Int) -> InboxItem {
        InboxItem(
            kind: kind, itemId: id, title: "t", summary: "", createdAt: "2026-01-01T10:00:00Z", risk: "low",
            actions: []
        )
    }

    func testTheFirstPollAnnouncesNothing() {
        XCTAssertEqual(InboxDiff.newItems(current: [item("conversation", 1)], seen: nil), [])
    }

    func testOnlyUnseenItemsAreNew() {
        let current = [item("conversation", 1), item("planner_suggestion", 1), item("conversation", 2)]
        let fresh = InboxDiff.newItems(current: current, seen: ["conversation:1"])
        XCTAssertEqual(fresh.map(\.id), ["planner_suggestion:1", "conversation:2"])
    }

    func testTheBaselineRoundTripsAndForgetsClosedItems() throws {
        let suite = "janus.tests.\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }

        XCTAssertNil(InboxDiff.loadSeen(from: defaults))
        InboxDiff.saveSeen([item("conversation", 1), item("conversation", 2)], to: defaults)
        InboxDiff.saveSeen([item("conversation", 2)], to: defaults)
        XCTAssertEqual(InboxDiff.loadSeen(from: defaults), ["conversation:2"])

        // An empty inbox is still a baseline: the next item is announced.
        InboxDiff.saveSeen([], to: defaults)
        XCTAssertEqual(InboxDiff.loadSeen(from: defaults), [])
        InboxDiff.clearSeen(in: defaults)
        XCTAssertNil(InboxDiff.loadSeen(from: defaults))
    }

    func testInboxResponseDecodes() throws {
        let json = #"""
        {"items": [{"kind": "trigger_proposal", "id": 9, "title": "Automation proposed: Digest",
                    "summary": "Every morning", "created_at": "2026-01-01T10:00:00Z", "risk": "needs_web",
                    "actions": [], "open_url": "/settings?tab=runtime"}]}
        """#
        let items = try JSONDecoder().decode(InboxResponse.self, from: Data(json.utf8)).items
        XCTAssertEqual(items.map(\.id), ["trigger_proposal:9"])
        XCTAssertEqual(items[0].kindLabel, "Automation proposal")
    }
}

final class BaseURLTests: XCTestCase {
    func testHTTPSIsAcceptedForAnyHost() {
        XCTAssertTrue(BaseURL.isValid("https://janus.example.com"))
        XCTAssertTrue(BaseURL.isValid("https://janus.example.com/prefix"))
    }

    func testPlainHTTPIsOnlyAcceptedForThisMachine() {
        XCTAssertTrue(BaseURL.isValid("http://localhost:8080"))
        XCTAssertTrue(BaseURL.isValid("http://127.0.0.1:8080"))
        XCTAssertFalse(BaseURL.isValid("http://janus.example.com"))
        XCTAssertFalse(BaseURL.isValid("http://localhost.example.com"))
    }

    func testOtherInputIsRefused() {
        for value in ["", "janus.example.com", "ftp://janus.example.com", "https://", "not a url"] {
            XCTAssertFalse(BaseURL.isValid(value), value)
        }
    }

    func testNormalizeTrimsAndDropsTheTrailingSlash() {
        XCTAssertEqual(BaseURL.normalize("  https://janus.example.com/ \n"), "https://janus.example.com")
        XCTAssertNil(BaseURL.normalize("http://janus.example.com"))
    }
}

final class JanusDateTests: XCTestCase {
    func testEveryShapeTheAPISendsParsesToTheSameInstant() throws {
        let expected = try XCTUnwrap(JanusDate.parse("2026-01-02T03:04:05Z"))
        for value in [
            "2026-01-02T03:04:05", "2026-01-02T03:04:05.123456", "2026-01-02T03:04:05+00:00",
            "2026-01-02T04:04:05.5+01:00", "2026-01-02 03:04:05",
        ] {
            let parsed = try XCTUnwrap(JanusDate.parse(value), value)
            XCTAssertEqual(parsed.timeIntervalSince(expected), 0, accuracy: 1, value)
        }
    }

    func testUnparseableTextIsShownAsIs() {
        XCTAssertNil(JanusDate.parse("soon"))
        XCTAssertEqual(JanusDate.relative("soon"), "soon")
        XCTAssertEqual(JanusDate.time(""), "")
    }
}

final class JSONValueTests: XCTestCase {
    func testSummaryIsCompactAndOrdered() throws {
        let value = try JSONDecoder().decode(
            JSONValue.self, from: Data(#"{"b": [1, 2.5, true], "a": {"x": null}, "c": "text"}"#.utf8)
        )
        XCTAssertEqual(value.summary, "a: x: null, b: [1, 2.5, true], c: text")
        XCTAssertEqual(value.lines.map(\.name), ["a", "b", "c"])
    }

    func testANonObjectIsOneUnnamedLine() {
        XCTAssertEqual(JSONValue.string("cut json…").lines.map(\.value), ["cut json…"])
        XCTAssertTrue(JSONValue.null.lines.isEmpty)
    }
}
