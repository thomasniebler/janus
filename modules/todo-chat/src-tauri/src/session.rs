//! The login session and authenticated requests to Janus.

use crate::store::SessionStorage;
use reqwest::{
    cookie::{CookieStore, Jar},
    Client, StatusCode, Url,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{env, fs, path::PathBuf, sync::Arc};

#[derive(Clone, Default, Serialize, Deserialize)]
pub struct ConnectionSettings {
    pub base_url: String,
    pub conversation_id: Option<i64>,
    pub connected: bool,
    pub username: Option<String>,
    /// How long the login lasts; `None` while logged out.
    pub storage: Option<SessionStorage>,
    /// Why Janus could not check the saved login; it stays saved and is checked again.
    pub unreachable: Option<String>,
}

/// The login and how to reach Janus with it. Cheap to clone: a request works on a
/// snapshot, so no lock is held while Janus answers.
#[derive(Clone)]
pub struct Session {
    pub settings: ConnectionSettings,
    pub csrf_token: Option<String>,
    pub jar: Arc<Jar>,
    pub client: Client,
    /// The saved session has not been checked against Janus yet.
    pub restore_pending: bool,
}

/// Janus config the companion reads. Unknown keys (such as the retired
/// `[todo-chat] agent_id`) are ignored: chat always speaks as the user's
/// Janus character, so there is no agent to choose.
#[derive(Default, Deserialize)]
struct TodoChatConfig {
    base_url: Option<String>,
}

#[derive(Debug, PartialEq, Eq)]
pub enum RestoreValidationOutcome {
    Authenticated,
    Unauthenticated,
}

pub fn normalize_base_url(value: &str) -> Result<String, String> {
    let trimmed = value.trim().trim_end_matches('/');
    let parsed = Url::parse(trimmed).map_err(|_| "Die Janus-Adresse ist ungültig".to_string())?;
    if !matches!(parsed.scheme(), "http" | "https") || parsed.host().is_none() {
        return Err("Die Janus-Adresse muss mit http:// oder https:// beginnen".to_string());
    }
    Ok(trimmed.to_string())
}

pub fn endpoint(base_url: &str, path: &str) -> String {
    format!("{base_url}{path}")
}

fn todo_chat_config_path() -> PathBuf {
    let config_root = env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .or_else(|| env::var_os("HOME").map(|home| PathBuf::from(home).join(".config")))
        .unwrap_or_else(|| PathBuf::from(".config"));
    config_root.join("janus").join("config.toml")
}

fn load_todo_chat_config() -> TodoChatConfig {
    fs::read_to_string(todo_chat_config_path())
        .ok()
        .and_then(|contents| toml::from_str(&contents).ok())
        .unwrap_or_default()
}

/// What is saved between runs: enough to log in again, never the password.
pub fn session_material(session: &Session) -> Value {
    if session.csrf_token.is_none() {
        return json!({"base_url": session.settings.base_url});
    }
    let cookie = Url::parse(&session.settings.base_url)
        .ok()
        .and_then(|url| session.jar.cookies(&url))
        .and_then(|value| value.to_str().ok().map(str::to_string))
        .unwrap_or_default();
    json!({
        "base_url": session.settings.base_url,
        "username": session.settings.username,
        "csrf_token": session.csrf_token,
        "cookie": cookie,
    })
}

pub fn build_client(jar: Arc<Jar>) -> Client {
    Client::builder()
        .cookie_provider(jar)
        .build()
        .unwrap_or_else(|_| Client::new())
}

pub fn session_from_material(material: Option<Value>) -> Session {
    let jar = Arc::new(Jar::default());
    let configured = load_todo_chat_config();
    let configured_base_url = configured
        .base_url
        .as_deref()
        .and_then(|value| normalize_base_url(value).ok());
    let mut settings = ConnectionSettings {
        base_url: configured_base_url
            .clone()
            .unwrap_or_else(|| "http://localhost:8080".into()),
        ..Default::default()
    };
    let mut csrf_token = None;
    if let Some(material) = material {
        if configured_base_url.is_none() {
            if let Some(base_url) = material.get("base_url").and_then(Value::as_str) {
                if let Ok(normalized) = normalize_base_url(base_url) {
                    settings.base_url = normalized;
                }
            }
        }
        settings.username = material
            .get("username")
            .and_then(Value::as_str)
            .map(str::to_string);
        csrf_token = material
            .get("csrf_token")
            .and_then(Value::as_str)
            .map(str::to_string);
        if let (Some(cookie), Ok(url)) = (
            material.get("cookie").and_then(Value::as_str),
            Url::parse(&settings.base_url),
        ) {
            jar.add_cookie_str(cookie, &url);
        }
    }
    let restore_pending = csrf_token.is_some();
    settings.connected = false;
    let client = build_client(jar.clone());
    Session {
        settings,
        csrf_token,
        jar,
        client,
        restore_pending,
    }
}

/// Why a request to Janus failed.
#[derive(Debug, PartialEq, Eq)]
pub enum RequestError {
    /// Janus no longer accepts the session.
    Unauthenticated,
    Failed(String),
}

fn error_detail(value: &Value) -> String {
    value
        .get("detail")
        .and_then(Value::as_str)
        .unwrap_or("Janus hat die Anfrage abgelehnt")
        .to_string()
}

pub async fn request_json(
    session: &Session,
    method: reqwest::Method,
    path: &str,
    body: Option<Value>,
) -> Result<Value, RequestError> {
    let failed = |error: reqwest::Error| RequestError::Failed(error.to_string());
    let mut request = session
        .client
        .request(method, endpoint(&session.settings.base_url, path));
    if let Some(token) = &session.csrf_token {
        request = request.header("X-CSRF-Token", token);
    }
    if let Some(payload) = body {
        request = request.json(&payload);
    }
    let response = request.send().await.map_err(failed)?;
    let status = response.status();
    if status == StatusCode::UNAUTHORIZED {
        return Err(RequestError::Unauthenticated);
    }
    let value = response.json::<Value>().await.map_err(failed)?;
    if !status.is_success() {
        return Err(RequestError::Failed(error_detail(&value)));
    }
    Ok(value)
}

fn parse_restore_validation_response(
    status: StatusCode,
    value: Value,
) -> Result<RestoreValidationOutcome, String> {
    if status.is_success() {
        return Ok(RestoreValidationOutcome::Authenticated);
    }
    if matches!(status, StatusCode::UNAUTHORIZED | StatusCode::FORBIDDEN) {
        return Ok(RestoreValidationOutcome::Unauthenticated);
    }
    Err(error_detail(&value))
}

/// Logs out locally. The caller saves the result with [`session_material`].
pub fn clear_authenticated_session(session: &mut Session) {
    let jar = Arc::new(Jar::default());
    session.client = build_client(jar.clone());
    session.jar = jar;
    session.csrf_token = None;
    session.restore_pending = false;
    session.settings.connected = false;
    session.settings.username = None;
    session.settings.conversation_id = None;
    session.settings.storage = None;
}

pub fn apply_restore_validation(session: &mut Session, outcome: RestoreValidationOutcome) {
    match outcome {
        RestoreValidationOutcome::Authenticated => {
            session.restore_pending = false;
            session.settings.connected = session.csrf_token.is_some();
        }
        RestoreValidationOutcome::Unauthenticated => clear_authenticated_session(session),
    }
}

pub async fn validate_restored_session(
    session: &Session,
) -> Result<RestoreValidationOutcome, String> {
    let response = session
        .client
        .get(endpoint(&session.settings.base_url, "/api/auth/me"))
        .send()
        .await
        .map_err(|error| error.to_string())?;
    let status = response.status();
    let value = response
        .json::<Value>()
        .await
        .map_err(|error| error.to_string())?;
    parse_restore_validation_response(status, value)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;
    use std::thread;

    fn run_async_test(test: impl std::future::Future<Output = ()>) {
        tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .expect("build tokio runtime")
            .block_on(test);
    }

    #[test]
    fn restored_sessions_start_disconnected_until_validation_succeeds() {
        let session = session_from_material(Some(json!({
            "base_url": "http://localhost:8080",
            "username": "alice",
            "agent_id": 7,
            "csrf_token": "stored-token",
            "cookie": "access_token=abc123",
        })));

        assert!(!session.settings.connected);
        assert!(session.restore_pending);
        assert_eq!(session.settings.username.as_deref(), Some("alice"));
        assert_eq!(session.csrf_token.as_deref(), Some("stored-token"));
    }

    #[test]
    fn parses_global_base_url_and_ignores_the_retired_agent_id() {
        let config: TodoChatConfig =
            toml::from_str("base_url = 'https://janus.example.com'\n[todo-chat]\nagent_id = 42\n")
                .expect("a config with the retired agent_id still parses");

        assert_eq!(
            config.base_url.as_deref(),
            Some("https://janus.example.com")
        );
    }

    fn test_session(base_url: &str, cookie: &str) -> Session {
        let jar = Arc::new(Jar::default());
        let url = Url::parse(base_url).expect("valid base url");
        jar.add_cookie_str(cookie, &url);
        Session {
            settings: ConnectionSettings {
                base_url: base_url.to_string(),
                conversation_id: Some(9),
                connected: false,
                username: Some("janus-user".to_string()),
                storage: None,
                unreachable: None,
            },
            csrf_token: Some("csrf-token".to_string()),
            jar: jar.clone(),
            client: build_client(jar),
            restore_pending: true,
        }
    }

    fn spawn_json_server(
        status_line: &str,
        body: &'static str,
    ) -> (String, thread::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").expect("bind test server");
        let address = listener.local_addr().expect("server address");
        let status_line = status_line.to_string();
        let handle = thread::spawn(move || {
            let (mut stream, _) = listener.accept().expect("accept request");
            let mut buffer = [0_u8; 4096];
            let read = stream.read(&mut buffer).expect("read request");
            let request = String::from_utf8_lossy(&buffer[..read]).to_string();
            let response = format!(
                "HTTP/1.1 {status_line}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                body.len()
            );
            stream
                .write_all(response.as_bytes())
                .expect("write response");
            request
        });
        (format!("http://{address}"), handle)
    }

    #[test]
    fn validate_restored_session_accepts_valid_sessions() {
        run_async_test(async {
            let (base_url, server) = spawn_json_server("200 OK", r#"{"username":"janus-user"}"#);
            let session = test_session(&base_url, "access_token=valid");

            let outcome = validate_restored_session(&session)
                .await
                .expect("validation succeeds");

            assert_eq!(outcome, RestoreValidationOutcome::Authenticated);
            let request = server.join().expect("join server");
            let normalized_request = request.to_ascii_lowercase();
            assert!(normalized_request.starts_with("get /api/auth/me http/1.1"));
            assert!(normalized_request.contains("cookie: access_token=valid"));
        });
    }

    #[test]
    fn validate_restored_session_treats_expired_or_revoked_sessions_as_disconnected() {
        run_async_test(async {
            let (base_url, _server) =
                spawn_json_server("401 Unauthorized", r#"{"detail":"Not authenticated"}"#);
            let mut session = test_session(&base_url, "access_token=expired");

            let outcome = validate_restored_session(&session)
                .await
                .expect("401 should not bubble as an error");
            apply_restore_validation(&mut session, outcome);

            assert!(!session.settings.connected);
            assert!(!session.restore_pending);
            assert_eq!(session.settings.username, None);
            assert_eq!(session.settings.conversation_id, None);
            assert_eq!(session.csrf_token, None);
        });
    }

    #[test]
    fn validate_restored_session_preserves_server_errors() {
        run_async_test(async {
            let (base_url, _server) = spawn_json_server(
                "500 Internal Server Error",
                r#"{"detail":"Janus is unavailable"}"#,
            );
            let session = test_session(&base_url, "access_token=valid");

            let error = validate_restored_session(&session)
                .await
                .expect_err("server errors should surface");

            assert_eq!(error, "Janus is unavailable");
        });
    }

    #[test]
    fn a_rejected_session_is_told_apart_from_other_failures() {
        run_async_test(async {
            let (base_url, _server) =
                spawn_json_server("401 Unauthorized", r#"{"detail":"Not authenticated"}"#);
            let expired = request_json(
                &test_session(&base_url, "access_token=expired"),
                reqwest::Method::GET,
                "/api/conversations/",
                None,
            )
            .await;
            assert_eq!(expired, Err(RequestError::Unauthenticated));

            let (base_url, _server) =
                spawn_json_server("422 Unprocessable Entity", r#"{"detail":"Title is empty"}"#);
            let invalid = request_json(
                &test_session(&base_url, "access_token=valid"),
                reqwest::Method::POST,
                "/api/planner/local/tasks",
                Some(json!({})),
            )
            .await;
            assert_eq!(
                invalid,
                Err(RequestError::Failed("Title is empty".to_string()))
            );
        });
    }

    #[test]
    fn a_logged_out_session_saves_no_credentials() {
        let mut session = test_session("http://localhost:8080", "access_token=abc123");
        assert_eq!(session_material(&session)["cookie"], "access_token=abc123");

        clear_authenticated_session(&mut session);

        assert_eq!(
            session_material(&session),
            json!({"base_url": "http://localhost:8080"})
        );
    }
}
