# CODEMAP: `src/janus/coaches/`

Coaches: a plan the owner follows, a question each evening, a verdict each week. Architecture: `docs/docs/tech-spec/coaches.md`.

| Need | Start here |
| --- | --- |
| What a kind of coach is | `definitions.py` (`CoachDefinition`, `DEFINITIONS`) |
| Questions, answers, weekly verdict; the worker's entry | `rhythm.py` (`run_due`) |
| Coach files, their weeks and clock | `service.py` |
| Starting a coach from the chat | `setup.py` |
| Traffic light, limits, shortening (pure) | `rules.py` |
| Reading a plan out of a grid of cells (pure) | `plan.py` |
| The spreadsheet: read, find cells again, write with a check | `sheet.py` |
| Everything a coach writes, and undo | `changes.py` |
| What a coach takes from a watch | `watch.py` |
| Open questions for the inbox | `questions.py` |
| The coach as the API and the tool return it | `status.py` |

Related: routes in `../api/coaches.py` and `../api/polar.py`; tools in `../agent_toolboxes/coaches.py`; rows in `../models/coaches.py`; Polar sign-in and recordings in `../services/watch_service.py`.
