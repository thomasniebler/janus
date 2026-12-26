//! Hears from Janus's `/ws/changes` socket that tasks or conversations changed elsewhere.

use crate::{
    chat::{build_request, websocket_url},
    session::{endpoint, Session},
};
use futures_util::StreamExt;
use reqwest::{cookie::CookieStore, Url};
use serde::Serialize;
use serde_json::Value;
use std::time::Duration;
use tokio_tungstenite::tungstenite::{protocol::frame::coding::CloseCode, Message};

/// Janus sends a heartbeat every 25 seconds.
const SILENCE_LIMIT: Duration = Duration::from_secs(80);
const FIRST_RETRY: Duration = Duration::from_secs(2);
const SLOWEST_RETRY: Duration = Duration::from_secs(30);

#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum Change {
    /// The connection stands. Anything may have changed before it did.
    Live,
    /// The connection is lost; it is being rebuilt.
    Offline,
    /// Janus changed data of these kinds, such as `planner`.
    Changed { domains: Vec<String> },
}

#[derive(Debug, PartialEq)]
enum Ended {
    Lost,
    /// Janus no longer accepts the session, so reconnecting is pointless.
    Rejected,
}

fn parse_change(text: &str) -> Option<Change> {
    let frame = serde_json::from_str::<Value>(text).ok()?;
    match frame["type"].as_str()? {
        "ready" => Some(Change::Live),
        "changed" => Some(Change::Changed {
            domains: serde_json::from_value(frame["domains"].clone()).ok()?,
        }),
        _ => None,
    }
}

async fn listen(session: &Session, emit: &mut impl FnMut(Change)) -> Ended {
    let Ok(base_url) = Url::parse(&session.settings.base_url) else {
        return Ended::Rejected;
    };
    let url = websocket_url(&endpoint(&session.settings.base_url, "/ws/changes"));
    let Ok(request) = build_request(&url, session.jar.cookies(&base_url), &base_url) else {
        return Ended::Rejected;
    };
    let connecting = tokio_tungstenite::connect_async(request);
    let Ok(Ok((mut socket, _))) = tokio::time::timeout(SILENCE_LIMIT, connecting).await else {
        return Ended::Lost;
    };
    while let Ok(Some(Ok(message))) = tokio::time::timeout(SILENCE_LIMIT, socket.next()).await {
        match message {
            Message::Text(text) => {
                if let Some(change) = parse_change(&text) {
                    emit(change);
                }
            }
            Message::Close(Some(frame)) if frame.code == CloseCode::Policy => {
                return Ended::Rejected
            }
            Message::Close(_) => break,
            _ => {}
        }
    }
    Ended::Lost
}

/// Reports changes until Janus rejects the session. Drop the future to stop earlier.
pub async fn watch(session: &Session, mut emit: impl FnMut(Change)) {
    let mut retry = FIRST_RETRY;
    loop {
        let mut was_live = false;
        let ended = listen(session, &mut |change| {
            was_live |= change == Change::Live;
            emit(change);
        })
        .await;
        emit(Change::Offline);
        if ended == Ended::Rejected {
            return;
        }
        if was_live {
            retry = FIRST_RETRY;
        }
        tokio::time::sleep(retry).await;
        retry = (retry * 2).min(SLOWEST_RETRY);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::session::session_from_material;
    use futures_util::SinkExt;
    use tokio::net::TcpListener;
    use tokio_tungstenite::tungstenite::protocol::CloseFrame;

    #[test]
    fn heartbeats_and_unknown_frames_are_no_change() {
        assert_eq!(parse_change(r#"{"type":"ping"}"#), None);
        assert_eq!(parse_change("nonsense"), None);
        assert_eq!(
            parse_change(r#"{"type":"changed","domains":["planner"]}"#),
            Some(Change::Changed {
                domains: vec!["planner".to_string()]
            })
        );
    }

    #[test]
    fn reconnects_after_a_lost_connection_and_stops_when_logged_out() {
        tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .start_paused(true)
            .build()
            .expect("runtime")
            .block_on(async {
                let listener = TcpListener::bind("127.0.0.1:0").await.expect("bind");
                let mut session = session_from_material(None);
                session.settings.base_url =
                    format!("http://{}", listener.local_addr().expect("address"));
                let server = tokio::spawn(async move {
                    for close in [
                        None,
                        Some(CloseFrame {
                            code: CloseCode::Policy,
                            reason: "".into(),
                        }),
                    ] {
                        let (stream, _) = listener.accept().await.expect("accept");
                        let mut socket = tokio_tungstenite::accept_async(stream)
                            .await
                            .expect("handshake");
                        socket
                            .send(Message::text(r#"{"type":"ready"}"#))
                            .await
                            .expect("ready");
                        socket.close(close).await.expect("close");
                        while let Some(Ok(_)) = socket.next().await {}
                    }
                });

                let mut seen = Vec::new();
                watch(&session, |change| seen.push(change)).await;

                server.await.expect("script succeeds");
                assert_eq!(
                    seen,
                    [Change::Live, Change::Offline, Change::Live, Change::Offline]
                );
            });
    }
}
