//! One chat turn over Janus's `/ws/chat` socket: frames in, events out, answers back.

use crate::session::{endpoint, Session};
use futures_util::{SinkExt, StreamExt};
use reqwest::{
    cookie::CookieStore,
    header::{HeaderValue, ORIGIN},
    StatusCode, Url,
};
use serde::Serialize;
use serde_json::{json, Value};
use std::time::Duration;
use tokio::sync::mpsc::UnboundedReceiver;
use tokio_tungstenite::tungstenite::{client::IntoClientRequest, Error, Message};

/// A ping goes out this often, so a dead connection is noticed while Janus thinks.
const PING_INTERVAL: Duration = Duration::from_secs(25);
/// Longest time without any frame, pongs included. A slow reply or an approval that waits
/// for the user keeps answering pings, so neither runs into this.
const SILENCE_LIMIT: Duration = Duration::from_secs(80);

/// Frames for clients with more features than the sidebar.
const IGNORED_PREFIXES: [&str; 7] = [
    "__TOOL_",
    "__PLAN_EVENT__:",
    "__UI_ACTION__:",
    "__UI_BLOCK__:",
    "__UI_INTROSPECT__:",
    "__USER_MESSAGE__:",
    "__STEERED__:",
];

/// What the sidebar shows while a reply arrives.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum ChatEvent {
    Conversation {
        id: i64,
    },
    /// A reply begins.
    Start,
    Delta {
        text: String,
    },
    /// A tool call changed: `call_id`, `tool_name`, `phase`, `approval`.
    Tool {
        call: Value,
    },
    /// A tool call waits for the user.
    Approval {
        request: Value,
    },
    Stopped,
    End,
}

#[derive(Debug, PartialEq)]
enum Frame {
    Event(ChatEvent),
    /// Replies that come before the one to the message sent on this socket.
    EarlierReplies(usize),
    Error(String),
    Ignored,
}

/// Janus escapes error text for HTML; the sidebar renders plain text.
fn unescape_html(text: &str) -> String {
    text.replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&#x27;", "'")
        .replace("&amp;", "&")
}

fn json_event(body: &str, event: impl FnOnce(Value) -> ChatEvent) -> Frame {
    match serde_json::from_str::<Value>(body) {
        Ok(value) if value.get("call_id").is_some_and(Value::is_string) => {
            Frame::Event(event(value))
        }
        _ => Frame::Ignored,
    }
}

fn parse_frame(text: &str) -> Frame {
    match text {
        "__START__" => return Frame::Event(ChatEvent::Start),
        "__END__" => return Frame::Event(ChatEvent::End),
        "__STOPPED__" => return Frame::Event(ChatEvent::Stopped),
        _ => {}
    }
    if let Some(id) = text.strip_prefix("__CONVERSATION_ID__:") {
        return id.parse().map_or(Frame::Ignored, |id| {
            Frame::Event(ChatEvent::Conversation { id })
        });
    }
    if let Some(message) = text.strip_prefix("__ERROR__:") {
        return Frame::Error(unescape_html(message));
    }
    if let Some(body) = text.strip_prefix("__TOOL_EVENT__:") {
        return json_event(body, |call| ChatEvent::Tool { call });
    }
    if let Some(body) = text.strip_prefix("__TOOL_APPROVAL__:") {
        return json_event(body, |request| ChatEvent::Approval { request });
    }
    if let Some(body) = text.strip_prefix("__RESUME__:") {
        let state = serde_json::from_str::<Value>(body).unwrap_or_default();
        let running = usize::from(state["running"] == true);
        return Frame::EarlierReplies(running + state["queued"].as_array().map_or(0, Vec::len));
    }
    if IGNORED_PREFIXES
        .iter()
        .any(|prefix| text.starts_with(prefix))
    {
        return Frame::Ignored;
    }
    Frame::Event(ChatEvent::Delta {
        text: text.to_string(),
    })
}

/// The frame that answers an approval request, or `None` for an unknown decision.
pub fn approval_answer(call_id: &str, decision: &str) -> Option<String> {
    matches!(decision, "approve" | "always" | "deny").then(|| {
        json!({"type": "tool_approval", "call_id": call_id, "decision": decision}).to_string()
    })
}

pub fn stop_request() -> String {
    json!({"type": "stop"}).to_string()
}

fn chat_url(session: &Session) -> String {
    // `tool_events` opts in to approval requests, `page_ui=0` out of actions on a web page,
    // `resume` into being told about a reply that is already running.
    let query = "tool_events=1&page_ui=0&resume=1";
    let path = match session.settings.conversation_id {
        Some(id) => format!("/ws/chat?conversation_id={id}&{query}"),
        None => format!("/ws/chat?{query}"),
    };
    // "http" becomes "ws" and "https" becomes "wss"; only the scheme changes.
    endpoint(&session.settings.base_url, &path).replacen("http", "ws", 1)
}

fn build_chat_request(
    url: &str,
    cookie: Option<HeaderValue>,
    origin: HeaderValue,
) -> Result<tokio_tungstenite::tungstenite::handshake::client::Request, String> {
    // Build from the URL so tungstenite adds the mandatory WebSocket handshake
    // headers, including Sec-WebSocket-Key. Passing a bare HTTP request skips
    // that generation and causes the server to reject the connection.
    let mut request = url
        .into_client_request()
        .map_err(|error| error.to_string())?;
    if let Some(cookie) = cookie {
        request.headers_mut().insert("Cookie", cookie);
    }
    request.headers_mut().insert(ORIGIN, origin);
    Ok(request)
}

fn websocket_origin(base_url: &str) -> Result<HeaderValue, String> {
    let parsed = Url::parse(base_url).map_err(|_| "Janus URL is invalid".to_string())?;
    HeaderValue::from_str(&parsed.origin().ascii_serialization())
        .map_err(|error| format!("Janus origin is invalid: {error}"))
}

/// Janus answers 403 when it does not know the address it was opened at.
fn connect_error(error: &Error, base_url: &str) -> String {
    match error {
        Error::Http(response) if response.status() == StatusCode::FORBIDDEN => format!(
            "Janus refused the chat connection. Its base_url or allowed_origins setting must name {base_url}"
        ),
        _ => error.to_string(),
    }
}

/// Sends `text` and reports the reply through `emit` until it is complete.
///
/// `answers` carries frames from the user to the running reply: approvals and stop.
pub async fn run_turn(
    session: &Session,
    text: &str,
    page_context: &str,
    mut answers: UnboundedReceiver<String>,
    mut emit: impl FnMut(ChatEvent),
) -> Result<(), String> {
    let base_url = Url::parse(&session.settings.base_url).map_err(|error| error.to_string())?;
    let request = build_chat_request(
        &chat_url(session),
        session.jar.cookies(&base_url),
        websocket_origin(&session.settings.base_url)?,
    )?;
    let (mut socket, _) = tokio_tungstenite::connect_async(request)
        .await
        .map_err(|error| connect_error(&error, &session.settings.base_url))?;
    let message = json!({"type": "message", "text": text, "page_context": page_context});
    socket
        .send(Message::text(message.to_string()))
        .await
        .map_err(|error| error.to_string())?;

    let mut earlier_replies = 0;
    let mut ping = tokio::time::interval(PING_INTERVAL);
    let silence = tokio::time::sleep(SILENCE_LIMIT);
    tokio::pin!(silence);
    loop {
        let incoming = tokio::select! {
            incoming = socket.next() => incoming,
            Some(answer) = answers.recv() => {
                socket.send(Message::text(answer)).await.map_err(|error| error.to_string())?;
                continue;
            }
            _ = ping.tick() => {
                // A failure shows up on the next read, after frames that already arrived.
                let _ = socket.send(Message::Ping(Default::default())).await;
                continue;
            }
            () = &mut silence => return Err("Janus stopped responding".to_string()),
        };
        silence
            .as_mut()
            .reset(tokio::time::Instant::now() + SILENCE_LIMIT);
        let frame = match incoming {
            Some(Ok(Message::Text(frame))) => frame,
            Some(Ok(Message::Close(_))) | None => {
                return Err("Janus closed the chat before the reply was complete".to_string())
            }
            Some(Ok(_)) => continue,
            Some(Err(error)) => return Err(error.to_string()),
        };
        match parse_frame(&frame) {
            Frame::Event(event) => {
                let ended = event == ChatEvent::End;
                emit(event);
                if ended && earlier_replies == 0 {
                    let _ = socket.close(None).await;
                    return Ok(());
                }
                if ended {
                    earlier_replies -= 1;
                }
            }
            Frame::EarlierReplies(count) => earlier_replies = count,
            Frame::Error(message) => return Err(message),
            Frame::Ignored => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::session::session_from_material;
    use std::{
        future::Future,
        sync::{Arc, Mutex},
    };
    use tokio::{
        net::{TcpListener, TcpStream},
        sync::mpsc::unbounded_channel,
    };
    use tokio_tungstenite::WebSocketStream;

    #[test]
    fn chat_request_includes_websocket_handshake_headers() {
        let request = build_chat_request(
            "ws://localhost:8080/ws/chat?conversation_id=4",
            None,
            websocket_origin("http://localhost:8080").expect("valid origin"),
        )
        .expect("valid WebSocket request");

        assert_eq!(request.method(), "GET");
        assert_eq!(request.headers().get("Connection").unwrap(), "Upgrade");
        assert_eq!(request.headers().get("Upgrade").unwrap(), "websocket");
        assert_eq!(
            request.headers().get("Sec-WebSocket-Version").unwrap(),
            "13"
        );
        assert!(request.headers().contains_key("Sec-WebSocket-Key"));
        assert_eq!(
            request.headers().get(ORIGIN).unwrap(),
            "http://localhost:8080"
        );
    }

    #[test]
    fn a_bold_word_in_a_reply_is_text_and_not_a_control_frame() {
        assert_eq!(
            parse_frame("__Wichtig__: heute"),
            Frame::Event(ChatEvent::Delta {
                text: "__Wichtig__: heute".to_string()
            })
        );
        assert_eq!(parse_frame("__TOOL_SELECTION__:{}"), Frame::Ignored);
        assert_eq!(parse_frame("__TOOL_APPROVAL__:broken"), Frame::Ignored);
    }

    #[test]
    fn errors_are_shown_as_plain_text() {
        assert_eq!(
            parse_frame("__ERROR__:Can&#x27;t reach &quot;gpt&quot;"),
            Frame::Error("Can't reach \"gpt\"".to_string())
        );
    }

    #[test]
    fn a_refused_origin_names_the_setting_to_change() {
        let mut response = http::Response::new(None);
        *response.status_mut() = StatusCode::FORBIDDEN;

        let message = connect_error(&Error::Http(response), "http://nas:8080");

        assert!(message.contains("allowed_origins setting must name http://nas:8080"));
    }

    #[test]
    fn only_known_decisions_are_sent() {
        assert!(approval_answer("c1", "approve").is_some());
        assert!(approval_answer("c1", "yes").is_none());
    }

    #[test]
    fn the_chat_url_opts_in_to_approvals_and_keeps_tls() {
        let mut session = session_from_material(None);
        session.settings.base_url = "https://http.example.com".to_string();
        session.settings.conversation_id = Some(4);

        assert_eq!(
            chat_url(&session),
            "wss://http.example.com/ws/chat?conversation_id=4&tool_events=1&page_ui=0&resume=1"
        );
    }

    type Server = WebSocketStream<TcpStream>;

    async fn say(server: &mut Server, frame: &str) {
        server
            .send(Message::text(frame))
            .await
            .expect("server sends");
    }

    async fn hear(server: &mut Server) -> Value {
        loop {
            let message = server.next().await.expect("open").expect("frame");
            if let Message::Text(text) = message {
                return serde_json::from_str(&text).expect("JSON frame");
            }
        }
    }

    /// Runs one turn against `script`, which plays Janus; `on_event` may answer events.
    fn play<Script: Future<Output = Server> + Send + 'static>(
        script: impl FnOnce(Server) -> Script + Send + 'static,
        answer: impl Fn(&ChatEvent) -> Option<String>,
    ) -> (Result<(), String>, Vec<ChatEvent>) {
        tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .expect("runtime")
            .block_on(async {
                let listener = TcpListener::bind("127.0.0.1:0").await.expect("bind");
                let mut session = session_from_material(None);
                session.settings.base_url =
                    format!("http://{}", listener.local_addr().expect("address"));
                let server = tokio::spawn(async move {
                    let (stream, _) = listener.accept().await.expect("accept");
                    let socket = tokio_tungstenite::accept_async(stream)
                        .await
                        .expect("handshake");
                    // Read to the end: closing with unread pings would reset the connection.
                    let mut socket = script(socket).await;
                    while let Some(Ok(_)) = socket.next().await {}
                });
                let events = Arc::new(Mutex::new(Vec::new()));
                let (sender, answers) = unbounded_channel();
                let seen = events.clone();
                let result = run_turn(&session, "Hi", "todo tree", answers, |event| {
                    if let Some(frame) = answer(&event) {
                        sender.send(frame).expect("turn is running");
                    }
                    seen.lock().expect("events").push(event);
                })
                .await;
                server.await.expect("script succeeds");
                let events = events.lock().expect("events").clone();
                (result, events)
            })
    }

    fn deltas(events: &[ChatEvent]) -> Vec<&str> {
        events
            .iter()
            .filter_map(|event| match event {
                ChatEvent::Delta { text } => Some(text.as_str()),
                _ => None,
            })
            .collect()
    }

    #[test]
    fn a_reply_arrives_piece_by_piece() {
        let (result, events) = play(
            |mut server| async move {
                assert_eq!(hear(&mut server).await["text"], "Hi");
                say(&mut server, "__CONVERSATION_ID__:7").await;
                say(&mut server, "__START__").await;
                say(&mut server, "Hello ").await;
                // A keep-alive ping is not part of the reply.
                server
                    .send(Message::Ping(b"ping"[..].into()))
                    .await
                    .expect("ping");
                say(&mut server, "there").await;
                say(&mut server, "__END__").await;
                server
            },
            |_| None,
        );

        assert_eq!(result, Ok(()));
        assert_eq!(events[0], ChatEvent::Conversation { id: 7 });
        assert_eq!(deltas(&events), ["Hello ", "there"]);
        assert_eq!(events.last(), Some(&ChatEvent::End));
    }

    #[test]
    fn an_approval_is_answered_while_the_reply_runs() {
        let (result, events) = play(
            |mut server| async move {
                hear(&mut server).await;
                say(&mut server, "__START__").await;
                say(
                    &mut server,
                    r#"__TOOL_APPROVAL__:{"call_id":"c1","tool_name":"create_task"}"#,
                )
                .await;
                let answer = hear(&mut server).await;
                assert_eq!(answer["type"], "tool_approval");
                assert_eq!(answer["call_id"], "c1");
                assert_eq!(answer["decision"], "approve");
                say(&mut server, "Done").await;
                say(&mut server, "__END__").await;
                server
            },
            |event| match event {
                ChatEvent::Approval { request } => {
                    approval_answer(request["call_id"].as_str()?, "approve")
                }
                _ => None,
            },
        );

        assert_eq!(result, Ok(()));
        assert_eq!(deltas(&events), ["Done"]);
    }

    #[test]
    fn a_reply_that_was_already_running_does_not_end_the_turn() {
        let (result, events) = play(
            |mut server| async move {
                say(&mut server, r#"__RESUME__:{"running":true,"queued":[]}"#).await;
                say(&mut server, "Earlier").await;
                say(&mut server, "__END__").await;
                say(&mut server, "Mine").await;
                say(&mut server, "__END__").await;
                server
            },
            |_| None,
        );

        assert_eq!(result, Ok(()));
        assert_eq!(deltas(&events), ["Earlier", "Mine"]);
    }

    #[test]
    fn a_connection_lost_mid_reply_is_an_error() {
        let (result, _) = play(
            |mut server| async move {
                say(&mut server, "Half a sen").await;
                server.close(None).await.expect("close");
                server
            },
            |_| None,
        );

        assert!(result
            .expect_err("incomplete reply")
            .contains("before the reply was complete"));
    }
}
