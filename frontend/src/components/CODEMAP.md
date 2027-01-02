# Components Code Map

React components; each one's stories, tests and `*Fixtures.ts` sit next to it. Behavior: `docs/docs/tech-spec/frontend.md`.

| Area | Files |
| --- | --- |
| Shell registry | `appShells.ts`, `useAppShell.ts`: lazy shell loader for `App.tsx`; ids in `../contexts/uiVersion.ts` |
| `layout/` | parts the shells share: `layout/CompactNav.tsx` (narrow row of UIv2), `layout/PhoneChatFrame.tsx` + `layout/PhoneMenu.tsx` (full-screen chat on a phone), `layout/OwlBand.tsx` (the owl in UIv2: band, or in the header on a phone), plus nav shared by every shell (`layout/useNavItems.ts`, PageSectionNav, NavBadge) |
| `layout-v2/` | UIv2 terminal shell; its page sidebars: `layout-v2/ShellRail.tsx`, `layout-v2/shellRailsContext.ts` |
| `layout-v4/` | UIv4 owl shell (light): `LayoutV4.tsx` (chat panel, talk bar), `AppNavV4.tsx` |
| `layout-v5/` | UIv5 plain shell (dark, minimal): `LayoutV5.tsx` (left navigation, owl top bar, chat column) |
| `features/now/` | What the owl shows in every shell: its mood in `useOwlStatus.ts`, the day ahead it reads in `dayAhead.ts` |
| `features/waiting/` | "Waiting for you" (`../pages/WaitingPage.tsx`): the list (`waitingQueries.ts`), its rows and answers in place (`WaitingAnswers.tsx`, `useAnswerWaiting.ts`), wording, the owl's line, approval cards whose reply went on (`ParkedApprovals.tsx`) |
| `ui/` | Atomic primitives; `Owl.tsx` is the UIv4 character, `FacetOwl.tsx` the one of the other shells, `SecretOwl.tsx` + `SecretOwlScene.tsx` the easter egg around both (`../lib/secretOwl.ts`, `../lib/pageWord.ts`, `../lib/owlSound.ts`) |
| Chat (`features/`) | BriefingChat (the chat view), ChatPanel / ChatTranscript / ChatMessageRow / JanusBubble / ReplyText (one open chat), JanusPost (what a thread says in the main chat), chatWindow / FinishedWork (short main chat: what is new, finished work as lines), ThreadCard / ThreadBar / ThreadPane / chatThreads (threads of the main chat), WorkSteps (a thread's steps), HandoverLine / MessageHandovers / handovers (messages passed on to threads), ThreadCloseQuestion / ThreadDoneNote (closing threads with their tasks), SubmitIdeaDialog, ChatInput / ChatComposer / TalkModePanel / chatActivity (input, queue, stop, voice), ChatAttachments (files), ConversationList, `features/ui-blocks/` (generative blocks, mail cards), `features/side-panel/` (tasks and mail beside the chat), TurnDetails (how Janus worked on the reply, behind one button), TurnSources (the facts and finished work it looked up) with TurnTimeline and ToolsetSelectionNote, turnTimelineDock, ToolCallInspector, ToolUndoButton (Undo on a tool line, with `../hooks/useToolUndos.ts` and `../toolUndoApi.ts`), ToolApprovalCard, DelegatedTasksPanel, TypingDots, `features/Janus*.tsx`, janusConversations |
| Domain (`features/`) | `features/Briefing*.tsx` (`BriefingWidget.tsx` is the card on the Day page), `features/Vacation*.tsx`, `features/Email*.tsx` + emailPriority, `features/Topic*.tsx`, `features/Knowledge*.tsx`, `features/Wiki*.tsx` (page text, sources, relations), YearInReview, YearWrapped, MemoryManager, RuleManager, SkillManager, SkillCatalogImport, SkillSuggestions, CharacterProfileManager + CharacterSampleCard, `features/characterState/` |
| Settings (`features/`) | `../pages/Settings.tsx` composes them, with nav groups, sub-tabs and legacy `?tab=` ids in `../pages/settingsTabs.ts` and the `ui/SubTabs.tsx` row; `features/*Config.tsx`, `features/*Settings.tsx`, `features/Account*.tsx`, PasswordChangeCard, LoginCodeCard (one-time code at sign-in, client `../lib/loginCodeApi.ts`), LLMModelSelect, ModelChoiceFields, GitHubModelsAzureFields, MCPRegistryManager (hosts ToolPermissions with `ToolLine.tsx`, `CategorySettings.tsx`, `toolGroups.ts`, `toolPolicyShared.ts`, A2AAgentManager, A2APeerManager, A2APeerQuestions with `peerQuestionCount.ts` for the Settings badge, InjectionClassifierCard), WhatsAppAccountManager, whatsappSetupSession |
| Automations | `../pages/AutomationsPage.tsx` composes them: RuntimeTriggerManager and `features/triggers/` (AutomationTemplates: ready-made automations, client `../automationTemplatesApi.ts`), `features/tasks/RunsTab.tsx`, `features/BriefingTab.tsx` |
| Page folders | `features/history/` (optional History page and its switch), `features/coaches/`, `features/day/` (Day page), `features/firstrun/` (the first steps after setup, `../pages/WelcomePage.tsx`), `features/search/` (the search field of the whole app, opened by Ctrl/Cmd+K or `layout/SearchButton.tsx`), `features/memory/` (Memory → About you), `features/tasks/`, `features/artifacts/` (what Janus made: chat card, view with versions, list), `features/topics/` (lists, pages and links of topics and knowledge, and the topic label with its choice), `features/planner/` (where the tasks live, reminders, calendar choice in Settings), `features/SyncProblem.tsx` (a source that does not sync), `features/stats/` |
| Documentation page | `features/MermaidDiagram.tsx` (draws the diagrams of `../pages/Documentation.tsx`) |
| Release notes | WhatsNewFlash, VersionLabel, ChangelogLink |

## Where to look

- Adding or renaming a shell: `../contexts/uiVersion.ts`, `appShells.ts`, `frontend/public/ui-shell-bootstrap.js`
- Counts in the navigation: `layout/useNavItems.ts`, `features/suggestionCounts.ts`
- Chat session and socket: `../contexts/ChatSessionContext.tsx` (turn state `useTurnState.ts`, queue `useOutbox.ts`, message being written `useDraft.ts` + `useDraftAttachments.ts`, leaving and rejoining a chat `useQueueHandover.ts` + `useResume.ts`); where a chat opens: `../contexts/chatNavigation.ts`, `../hooks/useThreadPane.ts`; frame parsing in `../lib/`
- Voice: `../lib/speech/` (engines: browser, server), `features/SpeechConfig.tsx`, `../hooks/useSpeech.ts`, `../hooks/useTalkMode.ts`, `../hooks/useDictation.ts`
- Brand mark (owl) on login and setup: `ui/JanusMark.tsx`
- Explanations behind a question mark: `ui/HelpTip.tsx`, or `help` on `ui/Input.tsx`
- Confirm prompts: `ui/ConfirmDialog.tsx` via `../hooks/useConfirmDialog.tsx`
