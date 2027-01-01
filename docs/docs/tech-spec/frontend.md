# Frontend Architecture

The web app is a React 19 single-page app in `frontend/`, built with Vite into `frontend/dist/` and served by the backend from the same origin. Stack: TypeScript, react-router 7, TanStack Query 5, axios, zod, Tailwind CSS 4, lucide-react icons, react-markdown.

## Structure

| Path | Contents |
| --- | --- |
| `src/App.tsx`, `src/main.tsx` | providers, routing, shell host |
| `src/pages/` | route-level pages, each a lazy chunk |
| `src/components/ui/` | primitives (Button, Input, Modal, ConfirmDialog, Card, Badge, Combobox) |
| `src/components/features/` | domain components that fetch their own data |
| `src/components/layout/`, `layout-v2/`, `layout-v3/`, `layout-v4/`, `layout-v5/` | the five app shells |
| `src/contexts/` | UI version, chat session, page context, page actions |
| `src/hooks/` | page context, domain-change sync, confirm dialog, media query |
| `src/lib/` | API modules, zod schemas, frame parsers, helpers |
| `src/api.ts`, `src/*Api.ts` | typed request functions |
| `src/generated/` | `openapi.json` and the generated `api.d.ts` |
| `e2e/` | Playwright specs and fakes |

Pages compose feature components; there are no monolithic pages. `src/components/CODEMAP.md` lists the components.

## Routing

| Route | Page |
| --- | --- |
| `/` | redirects to `/chat`, keeping the query |
| `/now` | Dashboard; in UIv4 the owl's page (`NowPage`) |
| `/waiting` | [Waiting for you](backend-api.md#waiting-for-you) (`WaitingPage`); opened from the owl's line, not in the navigation |
| `/dashboard` | the widget dashboard, in every shell |
| `/chat` | full-page chat |
| `/briefing` | Morning briefing |
| `/automations` | Tabs `automations` (definitions, proposals, webhooks), `runs` (runs and background steps with step traces, a link to their chat, and Delete for one that has not started) and `briefing` (briefing, Secretary, vacation). `/tasks`, `/settings?tab=runtime` and `/settings?tab=briefing` redirect here |
| `/memory` | Memory tabs: About you, Topics (topics and knowledge, `view=knowledge` for the second list, `view=groups` for the groups Janus suggests; open beside it: `topic=<id>`, `entry=<entity id>`, `page=<wiki page id>` or `wiki=<title>`; `tab=wiki` leads here too), Documents, Skills (the library and its suggestions; `/settings?tab=skills` leads here), Artifacts (the list, or one with `artifact=<id>`), Year in Review. All facts, Knowledge and Mail Prioritization Rules are linked from About you and join the tab row while open |
| `/day` | the next 14 days: events and tasks by day, planner suggestions, important mail; `/planner` redirects here |
| `/coaches` | [coaches](coaches.md): question, weeks, verdicts, settings, new coach |
| `/emails` | every mail, list and detail; linked from the Day page, not in the navigation |
| `/settings?tab=…` | settings tabs (below) |
| `/docs/*` | in-app documentation |
| `/setup`, `/login` | first-run setup and login, outside the shell |

`/events`, `/status` and `/errors` redirect to their Settings tabs. Unknown paths go to `/`.

Settings pages, grouped in the navigation (`pages/Settings.tsx`; ids and sub-tabs in `pages/settingsTabs.ts`):

| Group | Page (`?tab=`) | Sub-tabs (`&sub=`) |
|---|---|---|
| Setup | AI & Models (`system`) | `models` (LLM, models per surface), `capabilities` (semantic search, web search, image generation) |
| Setup | Connections (`connections`) | `mail` (mailboxes, mail ingestion), `calendar` (Google with Google Drive, Microsoft), `messaging` (WhatsApp, Telegram), `developer` (GitHub, Linear) |
| Setup | Tools & Safety (`tools`) | tool permissions, remote MCP, remote agents, injection classifier, self-evolution |
| Assistant | Character (`character`) | |
| Account | Security (`security`, with Web Push notifications and device tokens), Appearance (`appearance`) | |
| Monitoring | System Status, Stats, System Events, Error Groups (admins) | |

A page without sub-tabs has no `sub` parameter; an unknown `sub` falls back to the page's first sub-tab. The first-run default is AI & Models. `LEGACY_TABS` keeps the earlier top-level ids working (`accounts`, `mail-ingestion`, `whatsapp`, `github`, `linear`, `planner`): they resolve to their Connections sub-tab and the URL is rewritten. The OAuth callbacks land on `?tab=connections` (Google and Microsoft, which opens Calendar & tasks) and `?tab=tools` (MCP). The backend's `SETTINGS_TABS` allowlist for `ui_navigate` (`services/ui_actions.py`, mirrored in `contexts/uiActions.ts`) lists the page ids and the earlier top-level ids; `ui_navigate` takes a single `tab`, so an earlier id is how Janus reaches a Connections sub-tab.

**Google and Microsoft are hidden until they can be used.** `ConnectionsConfig` and `AccountManager` skip a provider whose `ConnectionStatus.configured` is false (an old connection keeps its card so it can be removed; the setup steps sit in the *Accounts* help). Tool lists (`ToolPermissions`, the trigger editor, the A2A `ToolPicker`) leave out every outside service that is not connected: they filter with `isShown` on the registry's `available`, and keep a tool that is already picked. The login page asks `/api/connections/sign-in-options`, and a new coach offers a Google Sheet only with `google_connected`.

## Interchangeable app shells

Five shells share every page and component; only the chrome differs, and UIv4 brings its own home page.

| Version | Name | Look |
| --- | --- | --- |
| `v1` | Classic | glass header and left sidebar |
| `v2` | Terminal | CRT look, icon command bar, chat drawer, page sidebars |
| `v3` | Rusty Console | rust-red console, typewriter type, chat drawer |
| `v4` | Owl | light sheet under a character that asks one question at a time, chat on demand |
| `v5` | Plain | one dark ground, hairlines, one accent, system monospace; pages on the left, chat as a broad column |

- **Registry.** `src/contexts/uiVersion.ts` declares `UI_VERSIONS`, the default and each shell's `<html>` class. `src/components/appShells.ts` maps each version to a dynamic import; `AppShellHost` renders the loaded one and keeps the previous shell on screen while a new one downloads.
- **Preference.** `?ui=v1|v2|v3|v4|v5` wins for one page load; otherwise `localStorage['ui_version']` seeds the value and `GET /api/auth/me` (the user's `ui_version`) is the source of truth. Settings → Appearance changes it.
- **No flash.** `public/ui-shell-bootstrap.js`, a blocking same-origin script (the CSP forbids inline scripts), sets the shell class before React mounts; `src/uiShellBootstrap.test.ts` keeps it in sync with the registry.
- **Theming.** UIv1 to UIv3 and UIv5 are dark (`dark` on `<html>`); UIv4 is light (`LIGHT_UI_VERSIONS`), so shared components use their light styles there. `ui-v2` to `ui-v5` adds the identity. Shared primitives are reskinned with the Tailwind variants `uiv2:` to `uiv5:`, never forked. `.ui-v4` in `src/index.css` also redefines the gray and primary colour tokens, which retints every shared component at once; `.ui-v5` does the same with its dark palette and sets the card variables (`--janus-card-*`), so shared components need no `uiv5:` variant to fit. Its typeface, Fredoka, is bundled (`@fontsource-variable/fredoka`), because the CSP allows fonts from the app's own origin only.
- **Brand mark.** The owl has one file per shell; the first three are one shape in three colourings: `public/assets/janus-v1.svg` (Classic, rounded tile), `janus-v2.svg` and `janus-v3.svg` (hard-edged like their shells). `janus-v4.svg` is the head of the UIv4 character; `janus-v5.svg` is the shared shape in the Plain palette. They are registered as `UI_VERSION_ICONS` in `src/contexts/uiVersion.ts`. Each draws only with its shell's palette. The tab is titled "Janus"; `index.html` links the Classic owl, and the shell bootstrap and `UIVersionProvider` swap the favicon with the shell. `components/ui/JanusMark.tsx` shows the active shell's owl on login, setup and the classic header. The desktop tray shows the Classic owl from `src/janus/desktop/janus-tray.png`, rendered with `npm run render:tray-icon`. `src/pageHead.test.ts` checks the files, palettes and corners; `tests/test_main.py` fails when the tray PNG no longer matches the Classic SVG.
- **Narrow screens.** UIv1 to UIv3 keep their navigation as a `Primary (compact)` row under the header (`layout/CompactNav.tsx`): all pages at once, as icons with short names (`NavItem.shortName`) and their counts. Below `md` the row above it holds the Janus mark, the owl with its line (`OwlInHeader`) and Logout. Classic uses it below `lg`, where its sidebar is hidden, the others below `md`. `pages/ChatPage.tsx` subtracts each shell's header height from `md` up, so a change there changes that offset.
- **Full-screen chat on a phone.** On `/chat` below `md`, `AppShellHost` renders `layout/PhoneChatFrame.tsx` instead of the shell: a fixed frame that follows `visualViewport`, because iOS lays the keyboard over the page without resizing it. The chat's head then has `layout/PhoneMenu.tsx`: every page, their counts, further actions and Logout.
- **Counts.** `useNavItems()` puts the number of waiting things on each entry, for every shell. Suggestions without a count of their own come from `GET /api/suggestions/counts` (`features/suggestionCounts.ts`), which the matching domains refresh over `/ws/changes`. `badgeOf()` adds counts and their spoken labels; Memory and Settings use it for their sections.
- **UIv2 layout.** The sidebars and the content form one group that is centred, so spare width on an ultrawide screen ends up at the screen edges. Content stops growing at 1800 px (plus gutters). The chat drawer sits right of the content, sticky below the top bar. From `xl` (1280 px) the shell adds page sidebars on `/chat` (conversations on the left, plan steps on the right, 20 rem) and `/settings` (section list on the left, 220 px). Pages fill them through `ShellRail` (`layout-v2/ShellRail.tsx`), which portals into the sidebar when the shell offers one and renders its `fallback` otherwise, so UIv1, UIv3 and narrow screens keep the inline layout and there is always one copy. The top bar is icon-only: the active page also shows its name, the others show it in a tooltip.
- **Owl band.** In UIv1 to UIv3 `layout/OwlBand.tsx` stands between header and page: `ui/FacetOwl.tsx` draws the owl in each shell's palette, with the same clock eye, counter eye, moods and line as UIv4 (`useOwlStatus()`). UIv2 and UIv3 keep it in their sticky top bar. The band is there from `md`; below, `OwlInHeader` puts the owl into the header row. Only one is ever mounted.
- **UIv4 layout.** On `/now` the owl fills the top and the page below it asks. On every other page the owl looks over the edge of the page's sheet, next to a line that says what it wants. The navigation sits at the bottom: Chat, Now and Nest (memory) with names, the rest as icons from `lg` and in a **More** menu below. The chat is closed until the user presses the talk bar; it opens as a panel over the page. Below `lg` only the home page has the talk bar, and it leads to `/chat`.
- **UIv5 layout.** `layout-v5/LayoutV5.tsx`: from `lg` the pages stand in a left column with the signed-in user at its foot; below `lg` they form one row under the top bar, all visible at once. The top bar carries the owl's line and `FacetOwl` (same `owl-band` test id as the other shells). On a wide screen (`DESKTOP_CHAT_MEDIA_QUERY`) the chat is a column right of the page, which a button in the top bar folds away; `/chat` shows no column. Below that width the shell mounts no chat at all, so the Chat page is the only one.
- **The owl.** `components/ui/Owl.tsx` draws it: the left eye is a clock, the right eye counts what waits. `useOwlStatus()` (`components/features/now/useOwlStatus.ts`) picks the mood from what the app already knows, strongest first: a tool call waits for approval (alert), Janus is replying (thinking), the planner cannot be read (sick), vacation mode (asleep), six or more booked hours (ruffled), nothing waits, no event is ahead and no task is overdue or due today (happy), otherwise awake. The number and the approval come from `useWaiting()` (`GET /api/waiting`), the same list as the `/waiting` page and the question on `/now`; `features/waiting/OwlLine.tsx` makes the line a link while something waits.
- **Secret owl mode.** An easter egg in every shell (`components/ui/SecretOwl.tsx`, wrapped around each living owl; login, setup and brand marks have none). Five taps on the owl within three seconds switch it on, five more switch it off; `lib/secretOwl.ts` keeps it in this browser's `localStorage`. While it is on, the owl acts every 15 to 40 seconds for three to six seconds: it shouts "HOO HOO I'M AN OWL" in a speech bubble with the extra mood `wild`, spits out a ball of fluff, or leaves its place and chases a mouse or a word across the page (`SecretOwlScene.tsx`). The word is a copy of one visible in `main` (`lib/pageWord.ts`); the page itself is not changed. Hoot, spitting and the mouse have a sound, made with Web Audio (`lib/owlSound.ts`); after a reload it starts with the first tap or key press on the page, as browsers require, and a tab in the background stays silent. The scene is drawn in a layer over the page that takes no clicks and is hidden from screen readers. Only the eyes blink, in turn and fewer than three times a second together; with `prefers-reduced-motion` eyes, bubble and ball stand still and no hunt starts.
- **NowPage.** `useOpenQuestions()` puts what waits for the user in one list: chats waiting for an approval, questions of [coaches](coaches.md), pending planner suggestions, new threads Janus started, suggested automations. The page shows the first one. Suggestions and coaches are answered in place, the others link to where they are answered; **Later** only reorders the list in the tab. Next to it stand the day ahead (`dayAhead.ts`: the rest of today's events, tasks overdue or due within a week) and important mail.
- **Page sections.** `layout/PageSectionNav.tsx` lists the sections of Settings, Memory and Automations as one run of small entries without a box or group titles, so it takes one or two rows above the page. As a sidebar (`rail`, UIv2 from `xl`) it stacks them under their group titles.
- **Compact on a phone.** Below `md`, cards take their padding from `--janus-card-pad` and `--janus-card-head-pad`, pages use smaller gaps and titles, `PageSectionNav` folds into one button that names the open section, and the tool categories under Tools & Safety start folded.
- **Explanations.** What a card, page or field is for sits behind a question mark: `ui/HelpTip.tsx` beside the heading, or the `help` prop of `Input` and `Select`. One to three short sentences. The popup uses the browser's top layer, so no card or dialog clips it. States, errors, empty states and warnings (data sent to a cloud model, costs, encryption) stay on the page.
- **Code splitting.** Each shell and each page is a lazy chunk. `src/lib/staleChunkReload.ts` reloads once (at most every 30 s) when a chunk from an older deploy is gone.

## Installable web app and Web Push

The app can be added to a Home Screen and receive notifications there; it does not work offline.

- **Manifest.** `public/manifest.webmanifest` (`display: standalone`, icons in `public/icons/`) and the `apple-touch-icon` and manifest links in `index.html`.
- **Service worker.** `public/sw.js` is plain JavaScript served at `/sw.js`, outside the bundle. It handles `push` (always shows a notification, alerts again when one replaces another with the same tag, sets the app badge where the browser can; `src/lib/appBadge.ts` clears it when the app is opened) and `notificationclick` (focuses the open window and navigates it, or opens one; same-origin paths only). It has no `fetch` handler and no cache, so the app always loads from the server. It is registered only when the user turns notifications on.
- **Browser side.** `src/lib/webPush.ts` detects support (`ready`, `needs-install` for an iPhone or iPad browser tab, `unsupported`), asks for permission and subscribes with the server's VAPID key. `subscribe()` is called synchronously from the click handler, because Safari grants the permission prompt only inside a user gesture; the key is therefore loaded before the click.
- **Settings card.** `components/features/PushNotificationsSettings.tsx` (Settings → Security) lists the user's devices through `src/lib/pushApi.ts`, marks the current browser by its endpoint, and offers a test and removal. Once a device is registered, `PushPreferencesForm.tsx` shows the occasions, reminders and quiet hours and saves each change at once. It takes the browser as a `PushBrowser` prop so stories and tests run without push APIs.

The server side is described in [backend API](backend-api.md#web-push).

## Provider tree

`App.tsx` nests `QueryClientProvider` → `BrowserRouter` → `UIVersionProvider` → `ErrorBoundary` → routes. For a signed-in user it adds `PageContextProvider` → `UIActionProvider` → `ChatSessionProvider`, which holds `DomainChangeSync` (runs `useDomainChangeSync`), `WhatsNewFlash` (release notes after an update) and the `AppShellHost`.

## Chat session

`ChatSessionProvider` (`src/contexts/ChatSessionContext.tsx`, read with `useChatSession()`) owns the tab's only `/ws/chat` socket and all chat state: active conversation, messages (last 50, more once older ones were loaded), draft (kept in `sessionStorage` per user), turn state, the outbox of queued messages, running tool calls, tool selection, pending approvals, live turn steps, connection error. Switching pages or shells never opens a second socket or loses the transcript. The tab shows one conversation; the others go on working on the server. A thread open beside the main chat has a second provider with `pinnedConversationId`: its own socket, draft and turn state.

- **Protocol.** It opens `/ws/chat?tool_events=1&resume=1` and parses the control frames (`src/contexts/chatFrames.ts`, `src/lib/toolCallEvents.ts`, `src/lib/planSteps.ts`, `src/lib/uiBlocks.ts`). Page-action and introspection requests go to `useChatSideFrames` (`src/hooks/useUIActions.ts`). Other text is appended to the streaming reply. Frame formats are in [Backend and API](backend-api.md#wschat).
- **Actions.** `sendMessage` (attaches the page snapshot), `sendText`, `stopReply`, `loadEarlier` (`useEarlierMessages.ts`), `selectConversation`, `deleteConversation`, `reconnect`. The socket reopens when the conversation changes, on **Reconnect**, and when a tab whose socket was dropped becomes visible again (`useReconnectOnReturn.ts`).
- **Switching chats.** Opening another conversation resets the turn state, so its composer is free at once. `useResume` (`src/contexts/useResume.ts`, frames in `chatResume.ts`) lines the transcript up with `__RESUME__`: it loads the conversation again when it is behind, cuts it at the message the running reply answers, and holds later frames until then. A socket takes messages only after that.
- **Turn state.** `useTurnState` (`src/contexts/useTurnState.ts`) follows `__START__`, `__END__`, `__STOPPED__` and tool events into `isBusy`, `isChatting`, `isStopping` and the running tool calls. Nothing locks the input.
- **Outbox.** `useOutbox` (`src/contexts/useOutbox.ts`) sends a message at once when the chat is idle and queues it otherwise (at most `MAX_QUEUED_MESSAGES`). The queue flushes one message per finished turn; a queued message can be edited (back into the draft), removed, or sent now as a `steer` frame, which shows as "adding to the current reply" until its `__STEERED__` marker places it (inline before the streaming reply, or as the next turn). Leaving a conversation sends what still waits to its session (`useQueueHandover.ts`), or parks it in the tab when the socket was not ready; on return the server's `queued` messages show as sent. After a reconnect a steering message waits again only when the server never got it. A message with files is never a `steer`. Drafts, their files and the stored conversation id go through `src/contexts/chatStorage.ts`.
- **Files.** `useDraft` (`src/contexts/useDraft.ts`) holds the message being written; `useDraftAttachments` uploads each picked, pasted or dropped file at once (`src/lib/chatAttachments.ts`), so sending is only a frame with ids. Photos are drawn on a canvas first: at most 2048 px, upright, without EXIF data such as the location. Previews load from the API, because the CSP allows no `blob:` images. `ChatAttachments.tsx` shows them above the input and in the transcript.
- **Composer.** `ChatInput` (`src/components/features/ChatInput.tsx`) renders `ChatComposerView` (autosizing textarea, Enter sends, Shift+Enter breaks lines, the queue, Stop, dictation, and an activity line from `chatActivity.ts`) or, in talk mode, `TalkModePanel`.
- **Voice.** `useSpeech` (`src/hooks/useSpeech.ts`) picks the `SpeechEngine` (`src/lib/speech/`): the browser's Web Speech API (`browserSpeech.ts`), or for each half that `GET /api/speech` reports as ready the server (`serverSpeech.ts`). The server engine records one phrase (`recorder.ts`), ends it at a pause (`pauseDetector.ts`, measured against the room's noise), uploads nothing when nobody spoke, and plays replies in order (`audioQueue.ts`); a sentence the provider cannot read is read by the device. `useTalkMode` (`src/hooks/useTalkMode.ts`) runs listen → send with `input_mode: "voice"` → read the reply aloud sentence by sentence (`speakable.ts` strips Markdown, links and code) → listen again; the microphone is off while Janus speaks, **Interrupt** stops speech and the reply, and three silent rounds pause it. `useDictation` only types into the draft.
- **Short main chat.** The main chat shows what is new since the last visit under a divider, a few messages above it, and finished work as fading lines (`chatWindow.ts`, `lib/chatVisit.ts`, `FinishedWork.tsx`; see [Memory](memory.md#what-a-visit-shows)). `ChatTranscript` opens at the divider without a visible scroll and loads earlier messages on a further pull at the top.
- **History page.** `/history` (`pages/HistoryPage.tsx`, `components/features/history/`) is listed in the navigation only while the user's switch is on (`useHistoryEnabled` in `useNavItems`). `layoutTimeline` turns the topics into bars in percent of the shown range; from `md` on they stand on a time axis with the selected topic below, on a phone they are a list by month. The switch is `HistoryTimelineSwitch` on Settings → Appearance.
- **Main chat and threads.** `ChatTranscript` places a `ThreadCard` under the reply that started a thread (from the `start_thread` result), or by time for one the user started, and shows each thread's `report` as a `JanusPost` where it was said (`placeThreads` in `chatThreads.ts`); a thread Janus opened by itself has no card. A post answers its question through the API (`useAnswerReport`), counts as read once it was on the screen (`IntersectionObserver`) unless its question is open, and leaves the buttons to the thread while that is open beside it. Everything Janus says stands in a `JanusBubble`, styled per shell. `openConversation` of `ChatNavigationContext` decides where a chat opens: on the Chat page from 1280 px a thread opens in `ThreadPane` beside the main chat (`useThreadPane.ts`, kept per tab), everywhere else in the tab's session with `ThreadBar` leading back. On a phone the page shows the list or the chat, switched with tabs.
- **Passed on.** `placeHandovers` (`handovers.ts`) puts what Janus passed on under the user's message it came from, from the `handover_id` in the results of `send_to_thread`; `HandoverLine` leads to the thread and offers **Move**. The `['conversations', 'handovers']` query refreshes with the conversation list. Taken back into the main chat, the words are sent as a new message by the client.
- **Steps.** `WorkSteps.tsx` draws a thread's `work_steps`: `WorkStepsPreview` on the card (inside the card's button, so a click on a step opens the thread) and `WorkStepsFold` in the head of the open thread. The current step turns only while the thread's state is `running`. `conversations` events keep both live.
- **Threads and tasks.** `ThreadDoneNote` (under a report) shows that Janus closed the thread and takes it back. `ThreadCloseQuestion` asks about a thread with `close_asked` wherever the user may have ticked its task off: in the tasks panel in the task's place (`tasksInQuestion`), on the Day page, and at the thread in the main chat.
- **List.** `ConversationList` shows the main chat, then the open threads, and folds done threads and earlier chats into one row each (`FoldedSection` in `JanusConversationMarkers.tsx`); whether a row is open is kept per browser. Only the Chat page has it; the panel offers **Back to the main chat** in an earlier chat.
- **Restore.** `useRestoredConversation`: the active conversation id is kept in `sessionStorage` per user; on mount its messages load before the socket opens. Without one, or when it no longer loads, the main chat opens; it also takes the place of a deleted open chat (`useConversationDeletion.ts`). A change of signed-in user drops the previous session.
- **Tool calls.** `ToolCallInspector` shows one chip per call; expanding it shows the redacted arguments and result preview as plain text in a `<pre>`, never Markdown or HTML. Stored calls from `GET /api/conversations/{id}` render the same.
- **Approval cards.** A `__TOOL_APPROVAL__` frame turns the call's chip into `ToolApprovalCard` (tool, reason, redacted arguments) with **Approve**, **Always allow** and **Deny**. The answer goes back as `{"type":"tool_approval",...}`; the next tool event collapses the card. A card survives leaving the chat; once its reply went on, `features/waiting/ParkedApprovals.tsx` shows it at the end of the transcript and answers over `/api/waiting`; the conversation list shows **Needs your approval** there and **Working…** while a reply runs (`JanusConversationMarkers.tsx`).
- **Turn details.** `TurnDetails` keeps the timeline, the picked tools and the withheld ones behind one button in the chat's head (in a thread pane, in its bar). The popover lies over the transcript, so nothing about a turn takes height from the chat. `ToolCallInspector` folds two or more calls of a reply into one line; approval cards and live page actions stay in sight.
- **Phones.** Below `md` the chat page [fills the screen](#interchangeable-app-shells) and shows the tabs in place of the title. Text fields a phone user types a message into are 16px, because iOS zooms the page into smaller ones.
- **Reply text.** `ReplyText` puts the short notes Janus wrote between its tool calls on a quiet rail and the answer below in full strength. `lib/stepText.ts` finds them: live from the plan events, after a reload from the message's `step_ends`. The newest text, text longer than 400 characters or of several paragraphs, and text before `render_ui` or `finish_thread` are never notes.
- **Turn timeline.** `TurnTimeline` groups the reply's calls under the live turn steps; a step with an open approval shows as waiting. Steps are live only, and a reply without any shows no timeline.
- **Page context.** Pages publish what is on screen with `usePageContext()`/`usePageContextSection()` into a ref-backed registry (`PageContextProvider`, never rendered from). `fitPageContext` (`src/lib/pageContext.ts`) keeps only ids and short labels and fits the snapshot into 2 KB. Pages that publish nothing still send `{page, route}`.
- **Page actions.** Pages register their filters, item types, sections and forms with `usePageActions()`/`usePageContext(snapshot, actions)`. `UIActionProvider` executes a request only if it matches a registered target and an id in the current snapshot, and answers `ui_action_result`. Highlight and scroll use only `data-ui-item` and `data-ui-section` attributes. Executed actions show as chips with undo.
- **Introspection.** `src/lib/uiOutline.ts` serializes the visible page into a bounded outline (never form values, passwords, editable content, the chat panel or `data-janus-private` subtrees); `src/lib/uiIntrospection.ts` answers requests.
- **UI blocks.** `UIBlockList` renders blocks validated by the zod catalog in `src/lib/uiBlocks.ts`: text nodes only, safe links, images only from `/api/images/<id>`, charts as inline SVG. An unparsable block is shown as JSON. An action button only sends a chat message. `RepliesBlock` shows a question's answers and Skip (`contexts/useBlockAnswers.ts`, `lib/questionApi.ts`); buttons are disabled while a reply runs. `MailBlock` shows a stored mail with the draft Janus wrote: **Send reply** and **Skip** go to the API, not into the chat, and a failed send keeps the edited text.
- **Beside the chat.** `features/side-panel/` holds the Chat page's panel with the tabs Tasks and Mail, and Artifact once one was opened (`openArtifact`; `features/artifacts/`, which also has the chat card and the Memory tab). `useSidePanelState` opens it when a reply written while the page is open uses a task tool, and compares the open tasks with those from when the reply began (`panelTasks.ts`) to mark and undo changes; whatever changed them counts. It is a column of the page from 1280 px, a part of the right sidebar in UIv2, and below that a line above the composer that unfolds over the transcript. Tab and state are kept per browser. A thread pane covers it. **Reply** in the Mail tab sends a chat message that names the mail by id only, because subject and sender are third-party text.
- **Views.** `BriefingChat` is presentational (`compactSidebar` or `fullPage`). At `lg` and wider the chat is the shell's sidebar, drawer or panel, `--janus-side-chat` wide (`src/index.css`: 36 % of the window, at least 24 rem and at most 44 rem); below, only `/chat` has it. `/chat` (`ChatPage`) shows no second chat view and docks the turn timeline at `xl` (in UIv2, in the shell's right sidebar).

## Server state and live sync

- **TanStack Query is the client truth.** Feature components fetch and mutate their own data; `useState` holds only UI state. There is no global store.
- **Live sync.** `useDomainChangeSync` opens `/ws/changes` (`src/lib/domainChanges.ts`). `DOMAIN_QUERY_KEYS` maps each backend domain to query-key prefixes; `changed` frames are collected for 150 ms and invalidated in one pass; every `ready` frame invalidates all mapped domains; reconnects back off from 1 s to 30 s. Adding a domain means adding it on both sides; `tests/test_domain_changes.py` checks they match.
- **Timestamps.** The backend sends UTC, sometimes without an offset. Every server timestamp goes through `parseServerDate` and the `formatServer*` helpers in `src/lib/serverTime.ts`; never `new Date(value)` on a server string.

## API client and validation

- **One axios instance.** `src/lib/httpClient.ts` (re-exported by `api.ts`) uses same-origin cookies (`withCredentials`) and adds `X-CSRF-Token` to unsafe requests, fetching and caching the token from `/api/auth/csrf`.
- **Typed wrappers.** `src/api.ts` and the `lib/*Api.ts` modules wrap each endpoint. Types come from `src/generated/api.d.ts`, generated from the committed OpenAPI schema (`task openapi:generate`; `task openapi:check` in CI).
- **Runtime validation.** Critical responses are parsed with zod schemas (`src/lib/schemas.ts`, `runtimeSchemas.ts`, `knowledgeSchemas.ts`, `opsSchemas.ts`) through `parseResponse` (`src/lib/apiValidation.ts`). A drifted response fails at the call as an `ApiValidationError` naming method, path and field paths, never values.
- **Errors.** `src/lib/requestErrors.ts` turns backend errors into messages; `components/ui/ErrorBoundary.tsx` keeps a crash from blanking more than its subtree.
- **Translated pages.** Safari and Chrome replace text nodes when they translate the page, which makes React's next change there throw. `src/lib/translatedPage.ts`, installed in `main.tsx`, tolerates that; a translated text can stay on screen until its view is drawn anew.

## In-app documentation reader

`pages/Documentation.tsx` renders `docs/docs` inside the app at `/docs/*`.

- Navigation comes from `GET /api/docs/nav` (the Zensical nav); pages from `GET /api/docs/{path}`.
- `pages/documentationRoutes.ts` maps routes to source paths (`/docs/tech-spec` is the root `TECH_SPEC.md` through its alias) and resolves relative `.md` links, including `../../../TECH_SPEC.md`, to app routes.
- Markdown is rendered with react-markdown and `remark-gfm`; Zensical admonitions (`!!! note`) and content tabs (`=== "Tab"`) are converted to structure, never shown raw.
- A `mermaid` code block is drawn by `components/features/MermaidDiagram.tsx` in the shell's light or dark colours. The library is a lazy chunk that loads only on a page with a diagram; a block that cannot be drawn shows its source.
- A missing page shows an alert with a link back to the start page. The docs API needs a login.

## Tests

- **Vitest** (jsdom), next to the sources (`*.test.ts(x)`), with V8 coverage floors in `vitest.config.ts`.
- **Storybook** stories for shells and features; the built Storybook is served to admins at `/dev/storybook`.
- **Playwright** (`frontend/e2e/`) against a real backend on a fresh database with fakes for the LLM (`llm-stub.ts`), upstream services (`fake-upstream.ts`, `fakeIntegrations.ts`) and Neonize. Specs never depend on each other's state; CI runs them in four shards.
- **Lint.** ESLint with complexity and size limits (baselined in `eslint.baseline.json`), `tsc -b` in the build, knip for dead code.
