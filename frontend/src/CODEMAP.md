# Frontend Source Code Map

React app source. Behavior: `docs/docs/tech-spec/frontend.md`.

| Area | Files |
| --- | --- |
| Entry | `main.tsx`, `index.css`; `App.tsx` (routes, auth/setup gating, QueryClient, shell host) |
| API | `api.ts` (most endpoints, response-validated), `*Api.ts` (per-feature clients) |
| Types | `types.ts`, `conversationTypes.ts`, `connectionTypes.ts`, `statsTypes.ts` |
| `pages/` | Route-level pages |
| `components/` | [`components/CODEMAP.md`](components/CODEMAP.md) |
| `contexts/`, `hooks/` | Providers (UI shell, chat session, page context/actions) and shared hooks |
| `lib/` | HTTP client, zod response schemas (`lib/*Schemas.ts`, `lib/apiValidation.ts`), chat frame parsing, `lib/speech/` (speech engine adapter), helpers |
| `generated/` | OpenAPI types; never edit (`task openapi:generate`) |
| `test/` | Test setup, mocks and shared fixtures (`coachFixtures.ts`) |

Tests and stories sit next to their sources.

## Where to look

- `ApiValidationError`: `lib/schemas.ts` and siblings, then `lib/apiValidation.ts`
- Tab title and the owl per shell: `../index.html`, `../public/assets/janus-v*.svg`, `UI_VERSION_ICONS` in `contexts/uiVersion.ts`, `components/ui/JanusMark.tsx`; guarded by `pageHead.test.ts`
- Short main chat (what is new, finished work): `lib/chatVisit.ts`, `lib/episodeApi.ts`, `components/features/chatWindow.ts`, `components/features/FinishedWork.tsx`
- Live cache invalidation: `lib/domainChanges.ts`, `hooks/useDomainChangeSync.ts`
- Web Push: `lib/webPush.ts` (browser), `lib/pushApi.ts`, `lib/appBadge.ts`, `components/features/PushNotificationsSettings.tsx`, `PushPreferencesForm.tsx`; the worker is `../public/sw.js`
