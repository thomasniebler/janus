# iOS Code Map

SwiftUI client; spec and per-file roles in `docs/docs/tech-spec/mobile-ios.md`, build steps in `README.md`.

- `JanusMobile/project.yml`: XcodeGen project (app and unit-test targets, background-refresh identifiers)
- `JanusMobile/JanusMobile/`: app source
    - entry and wiring: `JanusMobileApp.swift`, `AppServices.swift`, `ContentView.swift`
    - REST and credentials: `APIClient.swift`, `TokenStore.swift`
    - `/ws/chat`: `ChatProtocol.swift` (frames, transcript state), `ChatEndpoint.swift`, `ChatStore.swift`
    - inbox and notifications: `InboxStore.swift`, `InboxDiff.swift`, `NotificationService.swift`
    - one file per screen: `*View.swift`
- `JanusMobile/JanusMobileTests/`: unit tests of the non-UI code
- `../scripts/ios_test.sh`: build and test, as CI runs it
