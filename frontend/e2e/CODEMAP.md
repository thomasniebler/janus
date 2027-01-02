# E2E Code Map

Playwright specs run against a real, disposable backend (`../playwright.config.ts`). Harness, running, and ports: "End-to-end tests" in `../../docs/docs/tech-spec/frontend.md`.

| Area | Files |
| --- | --- |
| Harness | `env.ts` (shared config), `global-setup.ts` (admin storage state), `fixtures.ts` (the test object every spec imports), `helpers.ts`, `backendSeed.ts` (seed the DB as a user), `freshBackend.ts` (user-less backend for setup) |
| Fakes | `llm-stub.ts` (scripted model), `fake-upstream.ts` (Google, Jira, Telegram), `fakeIntegrations.ts` (LLM providers, remote MCP), `fakeNeonize.ts`, `fake-neonize/` (Python stand-in for the WhatsApp client) |
| Chat | `wide-shell.spec.ts` (UIv2 sidebars and icon nav on wide screens), `owl-shell.spec.ts` (UIv4 home page, chat panel, phone navigation, secret owl mode), `plain-shell.spec.ts` (UIv5 chat column, phone without a second chat), `chat.spec.ts`, `chat-*.spec.ts`, `waiting.spec.ts` (the "Waiting for you" list, late approvals), `janus-started-conversations.spec.ts`, `chat-attachments.spec.ts` (images and documents), `chat-phone-layout.spec.ts` (room for the transcript on a phone, every shell), `question-buttons.spec.ts` (answers and Skip), `remote-agents.spec.ts`, `a2a-peers.spec.ts` (peers, answer tiers, approval) |
| Auth, dashboard | `login.spec.ts`, `login-code.spec.ts`, `setup.spec.ts`, `account-session.spec.ts`, `device-access.spec.ts`, `push-notifications.spec.ts`, `briefing.spec.ts`, `live-sync.spec.ts`, `version.spec.ts`, `translated-page.spec.ts`, `documentation.spec.ts`, `phone-navigation.spec.ts` (every shell at phone width, full-screen chat and its menu) |
| Mail | `emails.spec.ts`, `email-accounts.spec.ts`, `mail-rules.spec.ts`, `outlook-mailbox.spec.ts` |
| Memory, wiki | `about-you.spec.ts`, `memory.spec.ts`, `memory-still-true.spec.ts`, `memory-proposals.spec.ts`, `agent-memory.spec.ts`, `topics.spec.ts`, `topic-notes.spec.ts`, `topic-knowledge.spec.ts`, `knowledge-groups.spec.ts`, `artifacts.spec.ts`, `year-review.spec.ts`, `wiki-*.spec.ts` |
| Tasks, automations | `agent-tasks.spec.ts`, `run-transcript.spec.ts`, `delegation-wait.spec.ts`, `delegated-task-status.spec.ts`, `suggested-automations.spec.ts`, `automation-templates.spec.ts`, `webhooks.spec.ts`, `skill-suggestions.spec.ts`, `self-evolution.spec.ts`, `day.spec.ts`, `plan-my-day.spec.ts`, `planner.spec.ts` |
| History | `history-timeline.spec.ts` (switch, bars, decisions, phone list) |
| Coaches | `coaches.spec.ts` (Google Sheet through the fake Google, weekly coach), `coaches-chat.spec.ts` (setup in chat), `coaches-polar.spec.ts` (watch through a fake Polar) |
| Settings, connectors | `settings*.spec.ts` (`settings-phone.spec.ts`: help popups, folded menu, widths at phone size), `injection-classifier.spec.ts`, `tool-permission-modes.spec.ts`, `secretary-settings.spec.ts`, `vacation.spec.ts`, `character-state.spec.ts`, `character-voice.spec.ts`, `whatsapp.spec.ts`, `telegram.spec.ts`, `speech.spec.ts` (also talk mode) |

- Per-user data: run as a throwaway user; change instance settings via the admin request fixture and reset them in afterEach; answer in-app confirms with answerConfirm from `helpers.ts`, not page.on('dialog').
