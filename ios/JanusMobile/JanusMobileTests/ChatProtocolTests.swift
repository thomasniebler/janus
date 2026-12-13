import XCTest

@testable import JanusMobile

final class ChatProtocolTests: XCTestCase {
    func testControlFramesAreRecognized() {
        XCTAssertEqual(ChatFrame.parse("__START__"), .start)
        XCTAssertEqual(ChatFrame.parse("__END__"), .end)
        XCTAssertEqual(ChatFrame.parse("__STOPPED__"), .stopped)
        XCTAssertEqual(ChatFrame.parse("__CONVERSATION_ID__:42"), .conversationId(42))
        XCTAssertEqual(ChatFrame.parse("__ERROR__:model unavailable"), .error("model unavailable"))
    }

    func testMetadataThisClientDoesNotShowIsIgnored() {
        for frame in [
            "__TOOL_SELECTION__:{}", "__PLAN_EVENT__:{}", "__UI_BLOCK__:{}", "__UI_ACTION__:{}",
            "__UI_INTROSPECT__:{}", "__STEERED__:{}", "__TOOL_CALL__:send_email", "__TOOL_RESULT__:send_email",
            "__CONVERSATION_ID__:not-a-number", "__TOOL_EVENT__:not json", "__TOOL_APPROVAL__:{}",
        ] {
            XCTAssertEqual(ChatFrame.parse(frame), .ignored, frame)
        }
    }

    func testReplyTextIsKeptVerbatim() {
        XCTAssertEqual(ChatFrame.parse(" Hello"), .text(" Hello"))
        XCTAssertEqual(ChatFrame.parse("_Stopped._"), .text("_Stopped._"))
    }

    func testToolEventDecodesArgumentsWithTheirOriginalKeys() throws {
        let frame = ChatFrame.parse(
            #"__TOOL_EVENT__:{"call_id":"c1","tool_id":"planner.local.write","tool_name":"create_local_task","#
                + #""phase":"start","args":{"due_at":null,"title":"Buy milk","count":2},"args_truncated":false,"#
                + #""result_preview":null,"result_truncated":false,"duration_ms":null,"approval":null,"step_id":"s1"}"#
        )
        guard case let .toolEvent(call) = frame else {
            return XCTFail("expected a tool event, got \(frame)")
        }
        XCTAssertEqual(call.callId, "c1")
        XCTAssertEqual(call.toolName, "create_local_task")
        XCTAssertEqual(call.phase, "start")
        XCTAssertEqual(call.args?.lines.map(\.name), ["count", "due_at", "title"])
        XCTAssertEqual(call.args?.lines.map(\.value), ["2", "null", "Buy milk"])
    }

    func testApprovalRequestDecodes() {
        let frame = ChatFrame.parse(
            #"__TOOL_APPROVAL__:{"call_id":"c1","tool_id":"mail.send","tool_name":"send_email","#
                + #""display_name":"Send mail","risk_level":"high","reason":"Sends mail as you","#
                + #""args":{"to":"a@example.com"},"args_truncated":false,"timeout_seconds":120.0}"#
        )
        guard case let .approval(request) = frame else {
            return XCTFail("expected an approval request, got \(frame)")
        }
        XCTAssertEqual(request.callId, "c1")
        XCTAssertEqual(request.displayName, "Send mail")
        XCTAssertEqual(request.riskLevel, "high")
        XCTAssertEqual(request.args, .object(["to": .string("a@example.com")]))
    }

    func testOutboundFramesMatchWhatTheServerReads() throws {
        XCTAssertEqual(try object(ChatOutbound.message("hi \"there\"")), ["type": "message", "text": "hi \"there\""])
        XCTAssertEqual(
            try object(ChatOutbound.approval(callId: "c1", decision: .always)),
            ["type": "tool_approval", "call_id": "c1", "decision": "always"]
        )
        XCTAssertEqual(try object(ChatOutbound.stop()), ["type": "stop"])
    }

    private func object(_ json: String) throws -> [String: String] {
        try XCTUnwrap(JSONSerialization.jsonObject(with: Data(json.utf8)) as? [String: String])
    }
}

final class ChatTranscriptTests: XCTestCase {
    private func call(_ id: String, phase: String, approval: String? = nil) -> ToolCall {
        ToolCall(callId: id, toolName: "send_email", phase: phase, args: nil, resultPreview: nil, approval: approval)
    }

    private func request(_ id: String) -> ApprovalRequest {
        ApprovalRequest(
            callId: id, toolName: "send_email", displayName: "Send mail", riskLevel: "high", reason: "", args: nil
        )
    }

    func testATurnStreamsIntoOneReply() {
        var transcript = ChatTranscript()
        transcript.appendUserMessage("hello")
        for frame: ChatFrame in [.conversationId(7), .start, .text("Hi"), .text(" there"), .end] {
            transcript.apply(frame)
        }
        XCTAssertEqual(transcript.messages.map(\.content), ["hello", "Hi there"])
        XCTAssertEqual(transcript.messages.map(\.role), [.user, .assistant])
        XCTAssertFalse(transcript.isStreaming)
        XCTAssertEqual(transcript.conversationId, 7)
        XCTAssertTrue(transcript.hasConfirmedTurn)
    }

    func testToolEventsUpdateOneCallInPlace() {
        var transcript = ChatTranscript()
        transcript.apply(.start)
        transcript.apply(.toolEvent(call("c1", phase: "start")))
        transcript.apply(.toolEvent(call("c2", phase: "start")))
        transcript.apply(.toolEvent(call("c1", phase: "end")))
        XCTAssertEqual(transcript.messages.count, 1)
        XCTAssertEqual(transcript.messages[0].toolCalls.map(\.callId), ["c1", "c2"])
        XCTAssertEqual(transcript.messages[0].toolCalls.map(\.phase), ["end", "start"])
    }

    func testAnApprovalWaitsUntilItsCallMovesOn() {
        var transcript = ChatTranscript()
        transcript.apply(.start)
        transcript.apply(.toolEvent(call("c1", phase: "start")))
        transcript.apply(.approval(request("c1")))
        transcript.apply(.approval(request("c1")))
        XCTAssertEqual(transcript.pendingApprovals.map(\.callId), ["c1"])

        transcript.apply(.toolEvent(call("c1", phase: "blocked", approval: "timeout")))
        XCTAssertTrue(transcript.pendingApprovals.isEmpty)
    }

    func testAnsweringOrLosingTheConnectionClearsTheCard() {
        var transcript = ChatTranscript()
        transcript.apply(.start)
        transcript.apply(.approval(request("c1")))
        transcript.apply(.approval(request("c2")))
        transcript.answered(callId: "c1")
        XCTAssertEqual(transcript.pendingApprovals.map(\.callId), ["c2"])

        transcript.connectionLost()
        XCTAssertTrue(transcript.pendingApprovals.isEmpty)
        XCTAssertFalse(transcript.isStreaming)
    }

    func testAnErrorInTheFirstTurnDiscardsTheUncommittedConversation() {
        var transcript = ChatTranscript()
        transcript.apply(.conversationId(7))
        transcript.apply(.start)
        transcript.apply(.error(""))
        XCTAssertNil(transcript.conversationId)
        XCTAssertEqual(transcript.errorMessage, "Chat encountered an error.")
        XCTAssertFalse(transcript.isStreaming)
    }

    func testAnErrorInALaterTurnKeepsTheConversation() {
        var transcript = ChatTranscript()
        for frame: ChatFrame in [.conversationId(7), .start, .text("ok"), .end, .start, .error("boom")] {
            transcript.apply(frame)
        }
        XCTAssertEqual(transcript.conversationId, 7)
        XCTAssertEqual(transcript.errorMessage, "boom")
    }

    func testAStoredConversationLoadsWithItsToolCalls() throws {
        let json = #"""
        {"id": 3, "title": "Milk", "created_at": "2026-01-01T10:00:00", "updated_at": "2026-01-01T10:00:00",
         "origin": "janus", "unread": true, "messages": [
           {"id": 1, "role": "user", "content": "add milk", "created_at": "2026-01-01T10:00:00"},
           {"id": 2, "role": "assistant", "content": "Done.", "created_at": "2026-01-01T10:00:01", "ui_blocks": [],
            "tool_calls": [{"call_id": "c1", "tool_id": null, "tool_name": "create_local_task", "phase": "end",
                            "args": {"title": "Milk"}, "args_truncated": false, "result_preview": "ok",
                            "result_truncated": false, "duration_ms": 12, "approval": "approved"}]}]}
        """#
        let detail = try JSONDecoder().decode(ConversationDetail.self, from: Data(json.utf8))
        var transcript = ChatTranscript(detail: detail)

        XCTAssertEqual(transcript.conversationId, 3)
        XCTAssertEqual(transcript.messages.map(\.role), [.user, .assistant])
        XCTAssertEqual(transcript.messages[1].toolCalls.first?.approval, "approved")

        // A stored conversation is committed: an error in the next turn must not drop its id.
        transcript.apply(.start)
        transcript.apply(.error("boom"))
        XCTAssertEqual(transcript.conversationId, 3)
    }
}
