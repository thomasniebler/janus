mod changes;
mod chat;
mod session;
mod store;

use changes::Change;
use chat::ChatEvent;
use reqwest::{cookie::Jar, Client, Url};
use serde_json::{json, Value};
use session::{
    apply_restore_validation, clear_authenticated_session, endpoint, normalize_base_url,
    request_json, session_from_material, session_material, validate_restored_session,
    ConnectionSettings, RequestError, Session,
};
use std::sync::{Arc, Mutex as StdMutex};
use tauri::{ipc::Channel, Manager, PhysicalPosition, PhysicalSize, State};
use tokio::sync::{
    mpsc::{unbounded_channel, UnboundedSender},
    watch, Mutex, OnceCell,
};

struct AppState {
    session: Mutex<Session>,
    /// Set once the saved session was read. Read on first use and not at startup, because the
    /// desktop keyring may wait for the user to unlock it.
    loaded: OnceCell<()>,
}

impl AppState {
    fn new() -> Self {
        Self {
            session: Mutex::new(session_from_material(None)),
            loaded: OnceCell::new(),
        }
    }

    async fn load(&self) {
        self.loaded
            .get_or_init(|| async {
                let material = tauri::async_runtime::spawn_blocking(store::load)
                    .await
                    .ok()
                    .flatten();
                let mut session = self.session.lock().await;
                if !session.settings.connected {
                    *session = session_from_material(material);
                }
            })
            .await;
    }

    /// Saves `session` and notes how long it will last, unless the login changed meanwhile.
    async fn save(&self, session: &Session) {
        let material = session_material(session);
        let storage = tauri::async_runtime::spawn_blocking(move || store::save(&material))
            .await
            .unwrap_or(store::SessionStorage::Unsaved);
        let mut current = self.session.lock().await;
        if current.csrf_token == session.csrf_token {
            current.settings.storage = current.settings.connected.then_some(storage);
        }
    }

    /// Asks Janus without holding the session lock. A session Janus rejects is logged out.
    async fn request(
        &self,
        method: reqwest::Method,
        path: &str,
        body: Option<Value>,
    ) -> Result<Value, String> {
        let session = self.session.lock().await.clone();
        match request_json(&session, method, path, body).await {
            Ok(value) => Ok(value),
            Err(RequestError::Failed(message)) => Err(message),
            Err(RequestError::Unauthenticated) => {
                self.expire(&session).await;
                Err("Deine Anmeldung ist abgelaufen. Bitte melde dich neu an.".to_string())
            }
        }
    }

    async fn expire(&self, rejected: &Session) {
        let cleared = {
            let mut session = self.session.lock().await;
            if session.csrf_token != rejected.csrf_token {
                return; // A new login replaced it meanwhile.
            }
            clear_authenticated_session(&mut session);
            session.clone()
        };
        self.save(&cleared).await;
    }
}

/// Carries the user's answers to the running reply; `None` while Janus is idle.
#[derive(Default)]
struct RunningChat(StdMutex<Option<UnboundedSender<String>>>);

impl RunningChat {
    fn send(&self, frame: String) -> Result<(), String> {
        self.0
            .lock()
            .ok()
            .and_then(|sender| sender.as_ref()?.send(frame).ok())
            .ok_or_else(|| "Janus schreibt gerade keine Antwort".to_string())
    }
}

/// Counts calls of `watch_changes`: a new one ends the one before.
struct Watchers(watch::Sender<u64>);

struct SidebarVisibility(StdMutex<bool>);

#[tauri::command]
async fn get_connection_settings(state: State<'_, AppState>) -> Result<ConnectionSettings, String> {
    state.load().await;
    let snapshot = state.session.lock().await.clone();
    if !snapshot.restore_pending {
        return Ok(snapshot.settings);
    }
    let outcome = match validate_restored_session(&snapshot).await {
        Ok(outcome) => outcome,
        Err(error) => {
            return Ok(ConnectionSettings {
                unreachable: Some(error),
                ..snapshot.settings
            })
        }
    };
    let session = {
        let mut session = state.session.lock().await;
        if !session.restore_pending {
            return Ok(session.settings.clone());
        }
        apply_restore_validation(&mut session, outcome);
        session.clone()
    };
    // Also moves a session an older version kept in the kernel keyring.
    state.save(&session).await;
    Ok(state.session.lock().await.settings.clone())
}

#[tauri::command]
async fn save_connection_settings(
    state: State<'_, AppState>,
    base_url: String,
) -> Result<ConnectionSettings, String> {
    let base_url = normalize_base_url(&base_url)?;
    let mut session = state.session.lock().await;
    clear_authenticated_session(&mut session);
    session.settings.base_url = base_url;
    Ok(session.settings.clone())
}

#[tauri::command]
async fn login(
    state: State<'_, AppState>,
    base_url: String,
    username: String,
    password: String,
) -> Result<ConnectionSettings, String> {
    let normalized = normalize_base_url(&base_url)?;
    let jar = Arc::new(Jar::default());
    let client = Client::builder()
        .cookie_provider(jar.clone())
        .build()
        .map_err(|error| error.to_string())?;
    let response = client
        .post(endpoint(&normalized, "/api/auth/login"))
        .json(&json!({"username": username, "password": password}))
        .send()
        .await
        .map_err(|error| error.to_string())?;
    let status = response.status();
    if status == reqwest::StatusCode::UNAUTHORIZED {
        return Err("Benutzername oder Passwort stimmt nicht".to_string());
    }
    let payload = response
        .json::<Value>()
        .await
        .map_err(|error| error.to_string())?;
    if !status.is_success() {
        return Err(payload
            .get("detail")
            .and_then(Value::as_str)
            .unwrap_or("Die Anmeldung hat nicht geklappt")
            .to_string());
    }
    let csrf_token = payload
        .get("csrf_token")
        .and_then(Value::as_str)
        .map(str::to_string);
    let session = {
        let mut session = state.session.lock().await;
        session.client = client;
        session.jar = jar;
        session.csrf_token = csrf_token;
        session.restore_pending = false;
        // Conversation ids belong to one account on one Janus.
        let same_account = session.settings.base_url == normalized
            && session.settings.username.as_deref() == Some(&username);
        session.settings = ConnectionSettings {
            base_url: normalized,
            conversation_id: session.settings.conversation_id.filter(|_| same_account),
            connected: true,
            username: Some(username),
            storage: None,
            unreachable: None,
        };
        session.clone()
    };
    state.save(&session).await;
    Ok(state.session.lock().await.settings.clone())
}

#[tauri::command]
async fn list_local_tasks(
    state: State<'_, AppState>,
    include_completed: bool,
) -> Result<Vec<Value>, String> {
    let value = state
        .request(
            reqwest::Method::GET,
            &format!("/api/planner/local/tasks/tree?include_completed={include_completed}"),
            None,
        )
        .await?;
    value
        .as_array()
        .cloned()
        .ok_or_else(|| "Janus hat unerwartet geantwortet".to_string())
}

#[tauri::command]
async fn list_conversations(state: State<'_, AppState>) -> Result<Vec<Value>, String> {
    let value = state
        .request(reqwest::Method::GET, "/api/conversations/", None)
        .await?;
    value
        .as_array()
        .cloned()
        .ok_or_else(|| "Janus hat unerwartet geantwortet".to_string())
}

#[tauri::command]
async fn get_conversation(
    state: State<'_, AppState>,
    conversation_id: i64,
) -> Result<Value, String> {
    state
        .request(
            reqwest::Method::GET,
            &format!("/api/conversations/{conversation_id}"),
            None,
        )
        .await
}

#[tauri::command]
async fn set_conversation_id(
    state: State<'_, AppState>,
    conversation_id: Option<i64>,
) -> Result<ConnectionSettings, String> {
    let mut session = state.session.lock().await;
    session.settings.conversation_id = conversation_id;
    Ok(session.settings.clone())
}

#[tauri::command]
async fn create_local_task(
    state: State<'_, AppState>,
    title: String,
    parent_task_id: Option<i64>,
    urgency: String,
    due_at: Option<String>,
) -> Result<Value, String> {
    state
        .request(
            reqwest::Method::POST,
            "/api/planner/local/tasks",
            Some(json!({
                "title": title,
                "parent_task_id": parent_task_id,
                "urgency": urgency,
                "due_at": due_at,
            })),
        )
        .await
}

#[tauri::command]
async fn update_local_task(
    state: State<'_, AppState>,
    task_id: i64,
    patch: Value,
) -> Result<Value, String> {
    state
        .request(
            reqwest::Method::PATCH,
            &format!("/api/planner/local/tasks/{task_id}"),
            Some(patch),
        )
        .await
}

#[tauri::command]
async fn complete_local_task(state: State<'_, AppState>, task_id: i64) -> Result<Value, String> {
    state
        .request(
            reqwest::Method::POST,
            &format!("/api/planner/local/tasks/{task_id}/complete"),
            Some(json!({})),
        )
        .await
}

fn should_show_on_launch(args: impl IntoIterator<Item = String>) -> bool {
    args.into_iter().any(|arg| arg == "--toggle")
}

const SIDEBAR_WIDTH: u32 = 440;

fn sidebar_x(monitor_x: i32, monitor_width: u32) -> i32 {
    monitor_x + monitor_width.saturating_sub(SIDEBAR_WIDTH) as i32
}

fn place_as_sidebar(window: &tauri::WebviewWindow) {
    let monitor = window
        .available_monitors()
        .ok()
        .and_then(|monitors| {
            monitors
                .into_iter()
                .max_by_key(|monitor| monitor.position().x)
        })
        .or_else(|| window.current_monitor().ok().flatten());
    let Some(monitor) = monitor else {
        return;
    };
    let monitor_size = monitor.size();
    let monitor_position = monitor.position();
    let x = sidebar_x(monitor_position.x, monitor_size.width);

    let _ = window.set_size(PhysicalSize::new(SIDEBAR_WIDTH, monitor_size.height));
    let _ = window.set_position(PhysicalPosition::new(x, monitor_position.y));
}

fn set_sidebar_visibility(app: &tauri::AppHandle, visible: bool) {
    let Some(window) = app.get_webview_window("main") else {
        return;
    };
    if visible {
        place_as_sidebar(&window);
        let _ = window.show();
        let _ = window.set_focus();
    } else {
        let _ = window.hide();
    }
    if let Ok(mut state) = app.state::<SidebarVisibility>().0.lock() {
        *state = visible;
    }
}

fn toggle_sidebar(app: &tauri::AppHandle) {
    let visible = app
        .state::<SidebarVisibility>()
        .0
        .lock()
        .map(|state| !*state)
        .unwrap_or(true);
    set_sidebar_visibility(app, visible);
}

#[tauri::command]
fn hide_sidebar(app: tauri::AppHandle) {
    set_sidebar_visibility(&app, false);
}

/// Streams the reply to `text` into `events` and returns when it is complete.
#[tauri::command]
async fn send_chat(
    state: State<'_, AppState>,
    running: State<'_, RunningChat>,
    text: String,
    page_context: String,
    events: Channel<ChatEvent>,
) -> Result<(), String> {
    let (sender, answers) = unbounded_channel();
    {
        let mut running = running.0.lock().map_err(|error| error.to_string())?;
        if running.is_some() {
            return Err("Janus schreibt noch an der letzten Antwort".to_string());
        }
        *running = Some(sender);
    }
    let session = state.session.lock().await.clone();
    let mut conversation_id = session.settings.conversation_id;
    let result = chat::run_turn(&session, &text, &page_context, answers, |event| {
        if let ChatEvent::Conversation { id } = event {
            conversation_id = Some(id);
        }
        let _ = events.send(event);
    })
    .await;
    if let Ok(mut running) = running.0.lock() {
        *running = None;
    }
    let mut current = state.session.lock().await;
    if current.csrf_token == session.csrf_token
        && current.settings.conversation_id == session.settings.conversation_id
    {
        current.settings.conversation_id = conversation_id;
    }
    result
}

/// Answers an approval request of the running reply: `approve`, `always` or `deny`.
#[tauri::command]
fn answer_approval(
    running: State<'_, RunningChat>,
    call_id: String,
    decision: String,
) -> Result<(), String> {
    let frame = chat::approval_answer(&call_id, &decision)
        .ok_or_else(|| format!("Unbekannte Antwort: {decision}"))?;
    running.send(frame)
}

#[tauri::command]
fn stop_chat(running: State<'_, RunningChat>) -> Result<(), String> {
    running.send(chat::stop_request())
}

/// Reports changes in Janus to `events` until the next call or until the session ends.
#[tauri::command]
async fn watch_changes(
    state: State<'_, AppState>,
    watchers: State<'_, Watchers>,
    events: Channel<Change>,
) -> Result<(), String> {
    let mut latest = watchers.0.subscribe();
    watchers.0.send_modify(|count| *count += 1);
    let mine = *latest.borrow_and_update();
    let session = state.session.lock().await.clone();
    tokio::select! {
        () = changes::watch(&session, |change| { let _ = events.send(change); }) => {}
        _ = latest.wait_for(|count| *count != mine) => {}
    }
    Ok(())
}

/// Links in replies are model output, so only web addresses leave the sidebar.
fn web_link(url: &str) -> Result<Url, String> {
    Url::parse(url)
        .ok()
        .filter(|url| matches!(url.scheme(), "http" | "https"))
        .ok_or_else(|| "Nur Webadressen lassen sich öffnen".to_string())
}

#[tauri::command]
async fn open_link(url: String) -> Result<(), String> {
    let url = web_link(&url)?;
    let status = tauri::async_runtime::spawn_blocking(move || {
        std::process::Command::new("xdg-open")
            .arg(url.as_str())
            .status()
    })
    .await
    .map_err(|error| error.to_string())?;
    match status {
        Ok(status) if status.success() => Ok(()),
        _ => Err("Der Link lässt sich nicht öffnen".to_string()),
    }
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, args, _cwd| {
            if !args.iter().any(|arg| arg == "--toggle") {
                return;
            }
            toggle_sidebar(app);
        }))
        .manage(AppState::new())
        .manage(RunningChat::default())
        .manage(Watchers(watch::Sender::new(0)))
        .manage(SidebarVisibility(StdMutex::new(false)))
        .invoke_handler(tauri::generate_handler![
            get_connection_settings,
            save_connection_settings,
            login,
            list_local_tasks,
            create_local_task,
            update_local_task,
            complete_local_task,
            list_conversations,
            set_conversation_id,
            get_conversation,
            send_chat,
            answer_approval,
            stop_chat,
            watch_changes,
            open_link,
            hide_sidebar
        ])
        .setup(|app| {
            app.get_webview_window("main")
                .ok_or("main window missing")?;
            let visible = should_show_on_launch(std::env::args());
            set_sidebar_visibility(app.handle(), visible);
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running Todo Chat");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_web_addresses_can_be_opened() {
        assert!(web_link("https://example.com/a?b=c").is_ok());
        assert!(web_link("file:///etc/passwd").is_err());
        assert!(web_link("--help").is_err());
    }

    #[test]
    fn toggle_argument_shows_a_new_instance() {
        assert!(should_show_on_launch([
            "todo-chat".to_string(),
            "--toggle".to_string()
        ]));
        assert!(!should_show_on_launch(["todo-chat".to_string()]));
    }

    #[test]
    fn sidebar_position_uses_the_monitor_right_edge() {
        assert_eq!(sidebar_x(1920, 3440), 4920);
        assert_eq!(sidebar_x(0, 320), 0);
    }
}
