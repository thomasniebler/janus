# Mobile iOS Architecture

!!! note "Frozen"
    The app is frozen: it builds and its unit tests run when `ios/` changes, but it gets no new features and the web app installed to the Home Screen is the supported phone client. New server features are not held back for it.

`ios/JanusMobile` is a SwiftUI app for iOS 17+, generated with XcodeGen (`project.yml`). It is a client of the same REST API and `/ws/chat` the web app uses. It has five tabs: Inbox, Chat, Today, Tasks and More.

## Modules

| File | Role |
| --- | --- |
| `JanusMobileApp.swift`, `ContentView.swift` | app entry, login screen or tabs, the server-URL sheet, foreground inbox polling |
| `AppServices.swift` | the one set of long-lived objects, tab and chat routing (`AppRouter`), `BackgroundRefresh` |
| `AppSettings.swift`, `BaseURL.swift` | the API base URL, persisted on device, and its validation |
| `APIClient.swift` | every REST call over a cookie-less `URLSession` |
| `TokenStore.swift` | the session JWT and the device token in the Keychain |
| `SessionStore.swift` | signed-in state and the Today data |
| `InboxStore.swift`, `InboxDiff.swift`, `InboxView.swift` | the inbox, which items are new, the list and its swipe actions |
| `NotificationService.swift` | local notifications, the badge, notification taps |
| `ChatProtocol.swift`, `ChatEndpoint.swift` | `/ws/chat` frames, the transcript state they produce, the handshake |
| `ChatStore.swift`, `ChatView.swift`, `ConversationListView.swift` | the chat socket, the transcript with tool calls and approval cards, the conversation list |
| `DashboardView.swift`, `TasksView.swift`, `MoreView.swift` | Today, background tasks, skills and account |
| `Models.swift`, `JSONValue.swift`, `JanusDate.swift` | decoded response types, free-form JSON, timestamps |

`JanusMobileTests/` holds the unit tests for the parts without UI: frame parsing, transcript state, the inbox diff, URL validation, the handshake and decoding.

## Configuration

The only setting is the API base URL (default `http://localhost:8080`). `BaseURL.isValid` accepts `https://` for any host and `http://` only for `localhost`, `127.0.0.1` and `::1`, so credentials never travel in clear text to a remote host. A real device therefore needs an HTTPS endpoint in front of Janus. Saving a different URL signs out and clears both stored tokens.

## Authentication

- **Session.** `POST /api/auth/login` returns the JWT in its body. The app stores it in the Keychain (`kSecAttrAccessibleAfterFirstUnlock`) and sends it as `Authorization: Bearer` on every REST call and on the chat handshake. Its `URLSession` stores no cookies, so the CSRF check for cookie sessions does not apply. When the server answers `401`, the app drops the JWT and shows the login screen.
- **Device token.** After sign-in the app creates one [device token](auth-security.md#device-tokens) named after the device and uses it for the inbox. It outlives the JWT, so the background poll keeps working after the session expired. Sign-out revokes it; a `401` on the inbox drops it and the next poll uses the session. Signing in as another user discards the previous user's token and inbox baseline.

## Inbox and notifications

The app does not use Apple Push Notifications (the [web app](frontend.md#installable-web-app-and-web-push) offers Web Push instead). It polls `GET /api/inbox` with `If-None-Match` and creates notifications on the device, so item titles never pass through a third party.

- **Foreground.** While the app is active it polls every 60 seconds.
- **Background.** `BackgroundRefresh` registers the `BGAppRefreshTask` `dev.janus.mobile.inbox-refresh` (declared in `project.yml` with the `fetch` background mode) and requests the next run at least 15 minutes ahead. iOS decides when a run happens: typically a few times a day for an app in regular use, and never after the user force-quits it. Delivery is therefore delayed, and not guaranteed.
- **What is announced.** `InboxDiff` compares the polled items with the keys stored from the previous poll (`kind:id`) and announces the ones that were not there: one notification per item, titled by kind with the item's title as body. The first poll after sign-in only stores the baseline. The badge is the number of open items, and notifications of items that closed are withdrawn.
- **Taps.** A notification for a conversation opens it in Chat; any other opens the Inbox tab.

The inbox lists what [`/api/inbox`](backend-api.md) returns. Swipe actions are the item's own `actions` (`mark_read`, `dismiss`); items with `risk: needs_web` say so and are reviewed in the web app.

## Chat

- **Handshake.** `ChatEndpoint` builds `/ws/chat?tool_events=1&page_ui=0`, appended to the base URL's path so a deployment under a prefix works. It sends the JWT as a bearer and sets `Origin` to the base URL's origin, because the backend refuses a handshake without an allowed origin and `URLSessionWebSocketTask` sends none. That origin is allowed when it matches the server's `base_url`; otherwise it must be listed in `ALLOWED_ORIGINS`.
- **Capabilities.** `tool_events=1` brings tool events and approval requests. `page_ui=0` tells the backend there is no web page: page actions, UI blocks and introspection are refused for the model as they are for a client that did not opt in, so replies come as Markdown.
- **Frames.** `ChatFrame.parse` reads `__CONVERSATION_ID__`, `__START__`, `__END__`, `__STOPPED__`, `__ERROR__`, `__TOOL_EVENT__` and `__TOOL_APPROVAL__`, ignores the other control frames, and treats everything else as reply text. `ChatTranscript` is the state those frames add up to.
- **Approvals.** A `__TOOL_APPROVAL__` request shows a card with the tool, its reason and its redacted arguments. The answer is a `tool_approval` frame with `approve`, `deny` or `always`. A card disappears when its call moves on, the turn ends or the socket closes; a closed socket counts as a refusal on the server.
- **History.** The conversation list is `GET /api/conversations/`. Opening one loads `GET /api/conversations/{id}` (which marks a conversation Janus started as read) and then connects the socket with `conversation_id`. Swipe deletes a conversation.
- **Stop.** While a reply streams, the send button becomes a stop button that sends `{"type": "stop"}`.

Inline Markdown in replies is rendered; tool arguments, tool results, inbox text and task output are shown verbatim.

## Read-only views

Today shows `GET /api/dashboard/`. Runs lists `GET /api/runtime/tasks/` and a run's steps. More holds the skill library (`GET /api/skills`), the skill suggestions with their dismiss action, the notification status, the server URL and sign-out.

## Build and test

`scripts/ios_test.sh` generates the project, builds it and runs the unit tests on the newest available iPhone simulator. The `ios-build` CI job runs it on a macOS runner when `ios/` changes and nightly. Nothing is signed or distributed from CI.

## Not implemented

Remote push (APNs), UI blocks, page context, steering a running reply, voice input, creating or editing skills, approving trigger proposals and peer questions, memory, planner editing and mail actions.
