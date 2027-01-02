# Coaches

A coach keeps one plan with its owner: it asks short questions, judges each week, and may shorten the next one. The user guide is [Coaches](../coaches.md).

Two rules hold everywhere:

1. **No model call.** Questions, verdicts and changes are plain code. Only the setup may happen in chat, where the model fills in the settings and the owner approves them. The text of a plan is shown, never interpreted by a model.
2. **Only ever less.** `coach_rules.shortened()` and `fewer_units()` never return more than they are given.

## What a coach is

`services/coach_definitions.py` holds one `CoachDefinition` per kind of coach (`coaches.kind`). It names the four parts a coach is made of, and the other modules read them from there instead of knowing a kind themselves:

| Part | Fields | Read by |
| --- | --- | --- |
| Plan source | `sources`, `default_unit`, `watch_sports` | `coach_service.create`, `coach_watch.can_use` and `use` |
| Evening question | `unit_title`, `measured_title`, `hold_title`, `asks_effort`, `asks_complaints` | `coach_questions`, `coach_rhythm.answer` |
| Weekly verdict | `week_title`, `week_asks` (`sleep`, `stress`), `default_rules` | `coach_rhythm.close_week`, `coach_rules.rules_of` |
| Allowed changes | `can_shorten` | `coach_rhythm.close_week` |

What a definition does not ask is not stored, whoever sends it: an answer's effort, complaints, sleep or stress is dropped before it reaches the row, so a kind without complaints never goes on hold. A kind that may not shorten still gets its verdict, with a cut of 0. A kind without `watch_sports` takes nothing from a watch.

`DEFINITIONS` holds the kinds; `training` is the only one and the default. `coach_definitions.of(coach)` falls back to it for a kind this version does not know, so a coach never stops working. The API returns the parts a page needs as `definition` (`kind`, `label`, `asks_effort`, `asks_complaints`, `asks_sleep`, `asks_stress`, `can_shorten`); the forms show only the questions and limits it names. A model never sees it.

Adding a kind is one entry in `DEFINITIONS`. `tests/test_coach_definitions.py` registers a second kind and walks its question, answer, verdict and watch refusal through the unchanged modules.

## Modules

| Module | Job |
| --- | --- |
| `services/coach_definitions.py` | What a kind of coach is: plan sources, questions, verdict inputs, allowed changes; pure |
| `services/coach_plan.py` | Finds the columns of a plan in a grid of cells and reads its weeks; pure |
| `services/coach_rules.py` | Traffic light, limits and their ranges, shortening; pure |
| `services/coach_sheet.py` | Reads the spreadsheet, finds cells again, writes with a check |
| `services/coach_service.py` | Coach files, their weeks and clock |
| `services/coach_setup.py` | Starts a coach for the chat tool: detected columns, the owner's timezone |
| `services/coach_changes.py` | Everything a coach writes, with the value before it: reports, a shorter week, undo |
| `services/coach_rhythm.py` | Questions, answers, hold, weekly verdict, retry; entry `run_due` |
| `services/coach_watch.py` | What a coach takes from a watch: amounts by day, the week's sleep, a refused run |
| `services/watch_service.py`, `connectors/polar.py` | The Polar sign-in, reading and storing sessions and nights; Polar AccessLink |
| `services/coach_questions.py` | Open questions for the inbox |
| `services/coach_status.py` | The coach as the API and the tool return it |
| `services/drive_service.py`, `connectors/google_drive.py` | Google Drive, Docs and Sheets |

## Plan sources

`coaches.source` is `sheet` or `weekly`.

- **`sheet`.** The spreadsheet is the valid plan; `plan_cache` holds the weeks last read. The columns (`sheet_columns`) are detected once and confirmed by the owner. A plan is read again when it is older than 30 minutes and a question is due, before a week is judged, and before every write.
- **`weekly`.** `weekly_units` times `unit_amount`. A shorter week is a `coach_changes` row without a day.

## Rhythm

`startup._run_trigger_scheduler_tick` starts `run_due` on its own daemon thread (one at a time), because it may wait for Google. Each coach runs in its own `try`, so one broken coach does not stop the others. All times are on the coach's clock (`timezone`).

- **Question.** At most one `coach_checkins` row per coach and day (unique constraint), from `ask_at` on. Kinds: `unit`, `hold` (complaints reported earlier), `week` (last day: unit, sleep, stress). None on days without a target (unless the [watch](#watch) recorded something), while paused, or during a vacation. After three rows in a row that nobody answered, only `week` is asked. A `weekly` coach asks when the units left are at least the days left.
- **Hold.** A report with complaints sets `on_hold_since`. The owner ends it with the full plan (which undoes the shortening) or a short one.
- **Verdict.** `coach_reviews` holds one row per week. The week closes with the answer to `week`, by skipping it, or at 12:00 on the next day. Days without a report do not count against the owner; a week without any report is `unknown`.
- **Shortening.** `cut_status` is `none`, `suggested` (`may_shorten` is off; the owner applies it), `pending` (Google failed) or `done`. Skipped: days up to today, the goal date, text cells, formulas.
- **Retry.** A Google failure sets `sync_error` and `sync_due_at` (30 minutes); `catch_up` then reads the plan, writes missing reports and applies pending cuts.

## Watch

A coach counting `min` or `km` can take its amounts from a Polar watch through [Polar AccessLink](https://www.polar.com/accesslink-api/). It is offered only when the operator has set a client (`polar_client_id`, `polar_client_secret`).

- **Sign-in.** `GET /api/polar/auth-url?coach_id=` stores a single-use state (`oauth_states`, payload `polar:<coach id>`), Polar returns to `/api/polar/callback`, which redirects to `/coaches?polar=<result>`. When the returning browser is signed in, it must be the owner who started. Polar hands out data only after Janus registers the owner (`POST /v3/users`, with a random member id). Its token has no refresh; it stays valid until revoked and is Fernet-encrypted in `watch_connections` (one per user).
- **Choice.** `coaches.watch_sports` is `NULL` (never asked), `[]` (no) or the sports that count, keys of `watch_service.SPORTS`. The page asks at once only for a plan in a sheet; other coaches find it in their settings.
- **Reading.** Polling, so Janus needs no public address: `run_due` reads the sessions of owners with an active linked coach every 10 minutes and the nights every 3 hours, well inside Polar's limits. A failure is kept in `sync_error` and retried after 30 minutes; the coach then asks as it would without a watch. Failing nights do not hold up sessions. Polar lists sessions of 30 days, and only those uploaded after the registration.
- **Stored.** `watch_runs` (sport, local day and start, duration, distance, average pulse) and `watch_nights` (minutes asleep, sleep score, average pulse), each for 60 days; `run_due` deletes older rows even when Polar fails or every coach is paused. No route, no curve, no sleep stages.
- **Filling in.** `coach_watch.fill_in` adds up a day's sessions and writes `actual` and `watch_amount` into the day's row, then the sheet, without waiting for the question. A new row is `measured` until the evening, when it becomes the open question; a day without a plan is asked about too. Skipped and expired rows keep their amount, and every reader goes by `actual`, not by `status`. Measured days do not count as ignored questions.
- **The owner wins.** A report with a result clears `watch_amount`, and a day with an amount but no `watch_amount` is never filled in or changed. `POST /{id}/days/{day}/wrong-run` sets `is_refused`, which survives every later read, and takes the amount out of the sheet. Closed weeks stay as they are.
- **Sleep.** With at least 4 nights in the week, the average replaces the sleep question: good from a sleep score of 70, medium from 50, else bad; without scores good from 7 hours, medium from 6. An answer by the owner goes before it. The pulse is shown and never judged.
- **Ending.** A coach stops with an empty choice. When no coach of the owner uses the watch any more, also after deleting the last one, Janus unregisters at Polar and deletes the sign-in, sessions and nights. Amounts already filled in stay as reported ones. Local data goes even when Polar does not answer.
- **Models.** `coach_status.for_model` takes pulse, sleep, distance and times out of what the chat tools return. The amount of a day stays in.

## Writing into the owner's spreadsheet

Janus may hold access to the whole Drive, so code sets the limits:

- `GoogleDrive` has no method that deletes, moves or shares a file.
- `write_cells` is called only from `coach_sheet.py`, only with the coach's own `sheet_id` and tab.
- Before each write the header row is located again and its labels compared; a changed layout stops all writing. Rows are found by the date of their week, never by a stored number.
- A cell is written only while it holds the expected value. Otherwise the change becomes `overruled`, and the owner's value stays.
- Values are sent as `RAW`, so text never becomes a formula.
- Each write is a `coach_changes` row (`target`, `actual` or `feedback`) with the old and the new value. Undo puts the old value back under the same check.

## API

Everything is owner-scoped; a foreign id is `404`, a refusal `409`, a Google failure `502`.

| Route | Does |
| --- | --- |
| `GET`, `POST /api/coaches` | List (with `drive_allowed`), create |
| `GET /api/coaches/sheets`, `/sheets/preview` | Search spreadsheets; read one, detect its plan and show a sample week |
| `PATCH`, `DELETE /api/coaches/{id}` | Settings, pause; delete |
| `POST /{id}/refresh` | Read the plan and the watch again |
| `PUT /{id}/days/{day}` | Report a day |
| `POST /{id}/days/{day}/wrong-run` | Refuse what the watch recorded that day |
| `PUT /{id}/watch` | The sports taken from the watch; none stops using it |
| `GET /api/polar/auth-url`, `/api/polar/callback` | Connect Polar for a coach, and the way back |
| `POST /{id}/skip`, `/{id}/hold` | Skip the question; end or keep the hold |
| `POST /{id}/reviews/{review}/apply`, `/{id}/changes/{change}/undo` | Apply a suggested cut; undo a change |

A change publishes the `coaches` domain, so open pages refresh. The open question is the inbox kind `coach_question` (`dismiss` skips it).

## Choosing the sheet

The page lists the latest spreadsheets and runs the preview on the first five, so a sheet with a plan is marked before it is opened. A preview takes two requests to Google (tabs, first rows of up to ten tabs) and a third one when a plan is found, because Google limits requests per minute. Its answers are cached in the browser for five minutes.

## Agent access

- `coaches` (`list_coaches`) is read-only. `check_plan_sheet` in the `drive` toolbox is the preview.
- `coaches.start` (`start_coach`) is `required` and locked for unattended runs, because the coach then writes into the sheet without asking. The model passes the sheet's id, its name and its tab; the name must match, so the owner recognises the sheet on the card. Columns are detected by code, never passed by the model. The timezone comes from the owner's last coach, else from the morning briefing.

All of them return untrusted content. See [Google Drive in agent runs](llm-agent-safety.md#google-drive).
