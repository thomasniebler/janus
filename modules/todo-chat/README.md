# Todo Chat companion sidebar

Todo Chat is an optional Tauri 2 + React desktop companion for a Janus server,
local or remote. It is deliberately a Janus module: Janus remains the source
of truth for tasks, conversations, authentication, and chat. The companion
does not create a second task database. User-facing docs live in
`docs/docs/desktop.md` (Todo Chat companion).

## Prerequisites

- Janus configured and running, locally or remotely (normally
  `http://localhost:8080` for a local server).
- Node.js 18 or newer and npm.
- Rust and Cargo.
- `xdg-open` (package `xdg-utils`) to open links from replies.
- Linux desktop development libraries for Tauri/WebKitGTK. On Ubuntu/Debian:

  ```sh
  sudo apt-get install pkg-config libdbus-1-dev libwebkit2gtk-4.1-dev \
    libgtk-3-dev libappindicator3-dev librsvg2-dev patchelf
  ```

The packaged window stores its authenticated session material in the desktop
keyring (Secret Service), or in the kernel keyring until the next reboot when
no Secret Service runs. Passwords are used only during login and are never
placed in browser storage.

## Development

From the Janus repository root:

```sh
cd modules/todo-chat
npm --prefix frontend install
frontend/node_modules/.bin/tauri dev --config src-tauri/tauri.conf.json
```

The first launch opens a hidden resident window. Run the compiled process with
`--toggle` to show or hide it:

```sh
modules/todo-chat/src-tauri/target/debug/todo-chat --toggle
```

For a frontend-only preview, use Vite:

```sh
npm --prefix modules/todo-chat/frontend run dev
```

The browser preview can render the login surface, but Janus API calls require
the Tauri desktop shell. For browser development, allow `http://localhost:1420`
in Janus's `allowed_origins` setting.

## Code and tests

| Path | What it does |
| --- | --- |
| `src-tauri/src/lib.rs` | Tauri commands, window placement and toggle |
| `src-tauri/src/session.rs` | Login session, config file, requests to Janus |
| `src-tauri/src/store.rs` | Saving the session in a keyring |
| `src-tauri/src/chat.rs` | One chat turn over `/ws/chat`: frames in, events out, approvals back |
| `src-tauri/src/changes.rs` | Changes made elsewhere, from `/ws/changes`, with reconnecting |
| `frontend/src/App.tsx` | Connection, task changes, undo, and which mood the owl shows |
| `frontend/src/Owl.tsx` | The owl, drawn from the kind of each eye |
| `frontend/src/TaskList.tsx`, `TaskDetails.tsx`, `taskTree.ts` | Groups, rows and inline editing |
| `frontend/src/QuickAdd.tsx`, `quickAdd.ts`, `dates.ts` | One-line entry, reading and showing days |
| `frontend/src/ChatPane.tsx`, `chat.ts` | Transcript, live reply, conversation list |
| `frontend/src/approval.ts` | Puts an approval request into words; what it can't word stays raw |
| `frontend/src/styles.css` | All colors, as variables at the top |

The interface is in German. The font is bundled, and the content policy in
`tauri.conf.json` blocks `data:` URLs, so Vite must not inline assets.

```sh
npm --prefix modules/todo-chat/frontend test
npm --prefix modules/todo-chat/frontend run test:e2e
npm --prefix modules/todo-chat/frontend run lint
(cd modules/todo-chat/src-tauri && cargo test && cargo clippy --all-targets)
```

The browser tests in `frontend/e2e/` run the built sidebar in Chromium, with
`e2e/shell.ts` in place of the Rust commands; install the browser once with
`npx playwright install chromium`. CI runs the frontend checks (`todo-chat` in
`ci.yml`), not the Rust ones.

One Rust test needs a real, unlocked Secret Service and is skipped by default:

```sh
cd modules/todo-chat/src-tauri
dbus-run-session -- sh -c 'printf test | gnome-keyring-daemon --unlock --components=secrets && cargo test -- --ignored'
```

## Connect to Janus

1. Start Janus and complete its normal first-run setup.
2. Launch Todo Chat.
3. Enter the Janus base URL, your Janus username, and password.
4. Click **Anmelden**.
5. Write to Janus at the bottom, or pick an earlier conversation under
   **Verlauf**. Chat always speaks as your Janus character;
   there is no agent to choose.

In chat, Janus reads your local tasks through the `planner.local` toolbox and
changes them through `planner.local.write`, which asks for your approval on a
card in the chat (see *Read local planner* and *Change local planner* in
`docs/docs/tools.md`). The sidebar's task list and task controls call the
authenticated user's local-task API directly and do not depend on chat.

## Build and install the desktop binary

On Hyprland, the supported setup is a fixed right-edge companion sidebar. From
the repository root, this one command builds the release binary, installs and
enables the resident user service, creates `~/.config/janus/config.toml` when
needed, and installs a `Super+T` toggle plus the sidebar window rules:

```sh
task todo-chat:install
```

The installer manages `~/.config/hypr/conf.d/janus-companion.conf` and sources
it from `hyprland.conf`; it removes older Todo Chat bindings/rules so one press
of `Super+T` always performs exactly one toggle. The panel is fixed at 440 px
wide, full monitor height, and aligned to the right edge. It is intentionally
not configurable yet.

Todo Chat reads its endpoint from the shared Janus config, not from a compiled
default or an environment variable:

```toml
# ~/.config/janus/config.toml
base_url = "https://janus.example.com"
```

`base_url` is global. Chat always speaks as your Janus character, so there is
no agent to choose; an old `[todo-chat] agent_id` entry is ignored. A valid
global URL takes precedence over a stale URL saved in the desktop keyring.

For a manual build without the installer:

```sh
npm --prefix modules/todo-chat/frontend install
cd modules/todo-chat
frontend/node_modules/.bin/tauri build --bundles deb
```

Install the resulting package for your distribution, or copy the built binary
to `~/.local/bin/todo-chat`. The included user service is at
`modules/todo-chat/packaging/todo-chat.service`.

## Seamless Hyprland integration

Install the service and enable it for the graphical user session:

```sh
mkdir -p ~/.config/systemd/user
cp modules/todo-chat/packaging/todo-chat.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now todo-chat.service
```

The service expects the installed binary at `~/.local/bin/todo-chat`. Adjust
`ExecStart` in the unit if you install it elsewhere. Add a global toggle and
window rules to `~/.config/hypr/hyprland.conf`:

```ini
exec-once = systemctl --user start todo-chat.service
bind = SUPER, T, exec, /home/YOUR_USER/.local/bin/todo-chat --toggle
windowrule = match:class ^(todo-chat)$, float on
windowrule = match:class ^(todo-chat)$, size 440 monitor_h
windowrule = match:class ^(todo-chat)$, move monitor_w-window_w 0
windowrule = match:class ^(todo-chat)$, pin on
windowrule = match:class ^(todo-chat)$, animation slide right
```

The exact Hyprland syntax varies by release; keep the equivalent syntax used
by the rest of your local config. On Linux, Tauri exposes the binary name as
the window class: `todo-chat`. The app stays resident and hidden, while
`Super+T` slides the right-edge sidebar in or out. `Escape` closes an open
task or the chat first, then hides the window without stopping the process.

## Troubleshooting

- **Only `index.html` appears:** do not open the file directly. Run Vite or
  Tauri from the module commands above.
- **`cargo tauri` is unavailable:** use the module-local
  `frontend/node_modules/.bin/tauri` command, or install the Tauri CLI as a
  development dependency with `npm --prefix modules/todo-chat/frontend install`.
- **GTK/WebKit build errors:** install the Ubuntu/Debian packages in
  [Prerequisites](#prerequisites), then rerun the build.
- **Login succeeds but tasks are empty:** confirm the account has Janus-owned
  local tasks and that Janus is serving the local task tree endpoint. Tasks
  imported from Google or Jira are not shown.
- **You have to log in again after every reboot:** no Secret Service provider
  (GNOME Keyring, KWallet, KeePassXC) runs in your session.
- **The chat connection is refused:** the address in `config.toml` must be
  Janus's own `base_url` or listed in its `allowed_origins`.
- **The window does not appear:** check `systemctl --user status todo-chat`
  and send `todo-chat --toggle` once more; the resident process intentionally
  starts hidden.
