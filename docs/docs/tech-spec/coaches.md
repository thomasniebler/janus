# Coaches

A coach keeps one plan with its owner: it asks short questions, judges each week, and may shorten the next one. The user guide is [Coaches](../coaches.md).

Two rules hold everywhere:

1. **No model call.** Questions, verdicts and changes are plain code. Only the setup may happen in chat, where the model fills in the settings and the owner approves them. The text of a plan is shown, never interpreted by a model.
2. **Only ever less.** `coach_rules.shortened()` and `fewer_units()` never return more than they are given.

## Modules

| Module | Job |
| --- | --- |
| `services/coach_plan.py` | Finds the columns of a plan in a grid of cells and reads its weeks; pure |
| `services/coach_rules.py` | Traffic light, limits and their ranges, shortening; pure |
| `services/coach_sheet.py` | Reads the spreadsheet, finds cells again, writes with a check |
| `services/coach_service.py` | Coach files, their weeks and clock |
| `services/coach_setup.py` | Starts a coach for the chat tool: detected columns, the owner's timezone |
| `services/coach_changes.py` | Everything a coach writes, with the value before it: reports, a shorter week, undo |
| `services/coach_rhythm.py` | Questions, answers, hold, weekly verdict, retry; entry `run_due` |
| `services/coach_questions.py` | Open questions for the inbox |
| `services/coach_status.py` | The coach as the API and the tool return it |
| `services/drive_service.py`, `connectors/google_drive.py` | Google Drive, Docs and Sheets |

## Plan sources

`coaches.source` is `sheet` or `weekly`.

- **`sheet`.** The spreadsheet is the valid plan; `plan_cache` holds the weeks last read. The columns (`sheet_columns`) are detected once and confirmed by the owner. A plan is read again when it is older than 30 minutes and a question is due, before a week is judged, and before every write.
- **`weekly`.** `weekly_units` times `unit_amount`. A shorter week is a `coach_changes` row without a day.

## Rhythm

`startup._run_trigger_scheduler_tick` starts `run_due` on its own daemon thread (one at a time), because it may wait for Google. Each coach runs in its own `try`, so one broken coach does not stop the others. All times are on the coach's clock (`timezone`).

- **Question.** At most one `coach_checkins` row per coach and day (unique constraint), from `ask_at` on. Kinds: `unit`, `hold` (complaints reported earlier), `week` (last day: unit, sleep, stress). None on days without a target, while paused, or during a vacation. After three rows in a row that nobody answered, only `week` is asked. A `weekly` coach asks when the units left are at least the days left.
- **Hold.** A report with complaints sets `on_hold_since`. The owner ends it with the full plan (which undoes the shortening) or a short one.
- **Verdict.** `coach_reviews` holds one row per week. The week closes with the answer to `week`, by skipping it, or at 12:00 on the next day. Days without a report do not count against the owner; a week without any report is `unknown`.
- **Shortening.** `cut_status` is `none`, `suggested` (`may_shorten` is off; the owner applies it), `pending` (Google failed) or `done`. Skipped: days up to today, the goal date, text cells, formulas.
- **Retry.** A Google failure sets `sync_error` and `sync_due_at` (30 minutes); `catch_up` then reads the plan, writes missing reports and applies pending cuts.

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
| `POST /{id}/refresh` | Read the plan again |
| `PUT /{id}/days/{day}` | Report a day |
| `POST /{id}/skip`, `/{id}/hold` | Skip the question; end or keep the hold |
| `POST /{id}/reviews/{review}/apply`, `/{id}/changes/{change}/undo` | Apply a suggested cut; undo a change |

A change publishes the `coaches` domain, so open pages refresh. The open question is the inbox kind `coach_question` (`dismiss` skips it).

## Choosing the sheet

The page lists the latest spreadsheets and runs the preview on the first five, so a sheet with a plan is marked before it is opened. A preview takes two requests to Google (tabs, first rows of up to ten tabs) and a third one when a plan is found, because Google limits requests per minute. Its answers are cached in the browser for five minutes.

## Agent access

- `coaches` (`list_coaches`) is read-only. `check_plan_sheet` in the `drive` toolbox is the preview.
- `coaches.start` (`start_coach`) is `required` and locked for unattended runs, because the coach then writes into the sheet without asking. The model passes the sheet's id, its name and its tab; the name must match, so the owner recognises the sheet on the card. Columns are detected by code, never passed by the model. The timezone comes from the owner's last coach, else from the morning briefing.

All of them return untrusted content. See [Google Drive in agent runs](llm-agent-safety.md#google-drive).
