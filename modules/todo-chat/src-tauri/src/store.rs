//! Where the login session is kept between runs.
//!
//! The Secret Service (GNOME Keyring, KWallet, KeePassXC) survives a reboot, so it comes first.
//! The kernel keyring lives in memory only and is the fallback for desktops without one.

use keyring::{keyutils::KeyutilsCredential, secret_service::SsCredential, Entry};
use serde::{Deserialize, Serialize};
use serde_json::Value;

const KEYRING_SERVICE: &str = "todo-chat-janus-session";
const KEYRING_USER: &str = "session-material";

/// How long a saved session lasts.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SessionStorage {
    /// Kept across reboots.
    Persistent,
    /// Gone after a reboot.
    UntilReboot,
    /// Not saved at all: gone when the companion stops.
    Unsaved,
}

fn persistent_entry() -> keyring::Result<Entry> {
    let credential = SsCredential::new_with_target(None, KEYRING_SERVICE, KEYRING_USER)?;
    Ok(Entry::new_with_credential(Box::new(credential)))
}

fn kernel_entry() -> keyring::Result<Entry> {
    let credential = KeyutilsCredential::new_with_target(None, KEYRING_SERVICE, KEYRING_USER)?;
    Ok(Entry::new_with_credential(Box::new(credential)))
}

fn load_from(stores: [keyring::Result<Entry>; 2]) -> Option<Value> {
    stores
        .into_iter()
        .filter_map(|entry| entry.and_then(|entry| entry.get_password()).ok())
        .find_map(|raw| serde_json::from_str(&raw).ok())
}

fn save_to(
    persistent: keyring::Result<Entry>,
    kernel: keyring::Result<Entry>,
    material: &str,
) -> SessionStorage {
    if persistent
        .and_then(|entry| entry.set_password(material))
        .is_ok()
    {
        // One copy only: an older kernel copy must not outlive a logout.
        if let Ok(entry) = kernel {
            let _ = entry.delete_credential();
        }
        return SessionStorage::Persistent;
    }
    match kernel.and_then(|entry| entry.set_password(material)) {
        Ok(()) => SessionStorage::UntilReboot,
        Err(_) => SessionStorage::Unsaved,
    }
}

/// Reads the saved session. Blocks on D-Bus and possibly on an unlock prompt.
pub fn load() -> Option<Value> {
    load_from([persistent_entry(), kernel_entry()])
}

/// Saves the session in the most durable store available. Blocks like [`load`].
pub fn save(material: &Value) -> SessionStorage {
    save_to(persistent_entry(), kernel_entry(), &material.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use keyring::mock::MockCredential;

    fn working() -> Entry {
        Entry::new_with_credential(Box::new(MockCredential::default()))
    }

    fn missing() -> keyring::Result<Entry> {
        Err(keyring::Error::NoEntry)
    }

    #[test]
    fn saves_persistently_when_a_secret_service_answers() {
        assert_eq!(
            save_to(Ok(working()), Ok(working()), "{}"),
            SessionStorage::Persistent
        );
    }

    #[test]
    fn falls_back_to_the_kernel_keyring_and_says_so() {
        assert_eq!(
            save_to(missing(), Ok(working()), "{}"),
            SessionStorage::UntilReboot
        );
        assert_eq!(save_to(missing(), missing(), "{}"), SessionStorage::Unsaved);
    }

    #[test]
    fn loads_a_session_saved_by_an_older_version_from_the_kernel_keyring() {
        let kernel = working();
        kernel
            .set_password(r#"{"username":"alice"}"#)
            .expect("mock store accepts a password");

        let material = load_from([missing(), Ok(kernel)]).expect("session is found");

        assert_eq!(material["username"], "alice");
    }

    /// Needs a D-Bus session with an unlocked Secret Service, see the module README.
    #[test]
    #[ignore = "needs a running Secret Service"]
    fn round_trips_through_a_real_secret_service() {
        let material = serde_json::json!({"username": "alice"});

        assert_eq!(save(&material), SessionStorage::Persistent);
        assert_eq!(load(), Some(material));
        persistent_entry()
            .and_then(|entry| entry.delete_credential())
            .expect("test entry is removed");
    }
}
