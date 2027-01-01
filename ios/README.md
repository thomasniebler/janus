# Janus iOS App

This directory contains a native SwiftUI iOS client for Janus.

**Frozen.** This app is not developed further and gets no new features; it can fall behind the server. On a phone, use the web app installed to the Home Screen (see the Mobile page of the user guide): it has notifications, speech and uploads.

## Prerequisites

- Xcode 16+
- [XcodeGen](https://github.com/yonaskolb/XcodeGen) (`brew install xcodegen`)

## Generate and run

```bash
cd ios/JanusMobile
xcodegen generate
open JanusMobile.xcodeproj
```

Then choose an iOS simulator and run the `JanusMobile` target.

## Configuration

Set the Janus backend URL in the app's **Settings** screen (default: `http://localhost:8080`).
Use `https://` for remote servers; `http://` is accepted only for localhost development URLs.

This is intentional (see `AppSettings.isValidBaseURL`): the app refuses to send
your username/password and session cookie over plain HTTP to anything other
than `localhost`/`127.0.0.1`. A real iPhone has no `localhost` Janus server of
its own, so **you must put an HTTPS endpoint in front of your Janus backend**
before the app is useful off the simulator — see below.

## What the app does

- **Inbox**: what waits for you (conversations Janus started, planner suggestions, automation proposals, peer questions). Swipe to dismiss or mark read; items that need a review say "Review in the web app".
- **Chat**: your conversations, with history. Tool calls show in the reply, and a tool that needs your approval shows a card with Approve, Deny and "Always allow in chat".
- **Today**: today's schedule, tasks and recent mail.
- **Tasks**: runs of your automations and delegated tasks, with their steps.
- **More**: your skills and skill suggestions, the notification status, the server URL and sign-out.

## Notifications

The app notifies you about new inbox items. It does so by polling your Janus instance, not through Apple's push service: nothing about your inbox leaves your server except to your phone.

- While the app is open it checks every minute.
- In the background iOS decides when the app may check, usually a few times a day. A notification can therefore arrive hours after the item appeared.
- If you force-quit the app (swipe it away in the app switcher), iOS stops background checks until you open it again.
- Allow notifications when the app asks after sign-in, or later under **More → Notifications**. Background App Refresh must be on for Janus in the iOS Settings app.

## Backend requirement: allow-list the app's origin

The backend rejects a chat connection whose `Origin` header is not allowed. A browser sends one automatically; the app sends the origin of the configured API URL (such as `https://janus.example.com`). If Chat shows "Chat disconnected: Invalid Origin header", add that exact origin to `allowed_origins` in the backend's `settings.toml` and restart it. A deployment that serves its web app from that same origin needs no extra configuration.

## Tests

```bash
scripts/ios_test.sh   # from the repository root: generate, build, run the unit tests on a simulator
```

CI runs the same script on a macOS runner whenever `ios/` changes.

## Running on a physical iPhone

You need a Mac with Xcode. Steps on your Mac:

1. Install [Xcode](https://apps.apple.com/app/xcode/id497799835) (App Store)
   and `brew install xcodegen`.
2. `cd ios/JanusMobile && xcodegen generate && open JanusMobile.xcodeproj`.
3. In Xcode → Settings → Accounts, sign in with your Apple ID (a free account
   works, no paid Developer Program needed for personal device testing).
4. Select the `JanusMobile` target → **Signing & Capabilities** → check
   "Automatically manage signing" → choose your personal team.
5. Connect the iPhone via USB (or enable Wi-Fi debugging), trust the Mac when
   prompted on the phone, then pick the iPhone as the run destination and
   press ⌘R.
6. On first launch, iOS will refuse to run the app: on the iPhone go to
   **Settings → General → VPN & Device Management**, and trust your Apple ID's
   developer certificate. Re-run the app from Xcode afterward.
7. With a free Apple ID the build expires after **7 days** — reopen Xcode and
   re-run (⌘R) to renew it. A paid Developer Program membership (or
   TestFlight) removes that limit.

### Reaching your Janus server from the phone

Your iPhone and the Janus server don't share `localhost`, and (per above) the
app won't send credentials over plain HTTP to a non-localhost host. Pick one:

- **Reverse proxy with a real certificate** — put Janus behind Caddy/nginx/
  Traefik on a domain you control; Caddy gets you automatic HTTPS with one
  line (`your-domain.example.com { reverse_proxy localhost:8080 }`).
- **Tailscale** — join the Mac/server and the iPhone to the same tailnet, then
  use `tailscale serve` to expose Janus over HTTPS on the tailnet's `*.ts.net`
  hostname. No public exposure required.
- **Cloudflare Tunnel** (`cloudflared`) — exposes a local port over HTTPS
  through a Cloudflare-issued hostname without opening router ports.

Whichever you choose, put the resulting `https://…` URL into the app's
Settings screen.
