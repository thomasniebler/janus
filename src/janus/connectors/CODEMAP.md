# Connector Code Map

Provider clients used by `../planner_service.py` and `../services/`; a leaf package (imports no services or runtime).

| Files | Purpose |
| --- | --- |
| `base.py` | Connector interfaces |
| `google.py`, `google_endpoints.py`, `jira.py`, `microsoft_calendar.py` | Planner connectors |
| `google_errors.py` | Readable messages for Google API errors |
| `google_drive.py`, `microsoft_graph.py`, `azure_arm.py` | API clients, not connectors |
