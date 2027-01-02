# Repository Code Map

Start here; open the area's map and follow child maps only as far as needed.

| Path | Read next |
| --- | --- |
| `src/` (backend) | [`src/CODEMAP.md`](src/CODEMAP.md) |
| `frontend/` | [`frontend/CODEMAP.md`](frontend/CODEMAP.md) |
| `evals/` (behaviour scenarios, a labelled mail set and labelled chats for the memory write gate against a real model, golden memory questions) | `scenarios.py`, then `checks.py`, `harness.py`, `run.py`; mail: `mail_set.py`, `mail.py`, `mail_calls.py` (one call against four); memory write gate: `gate_set.py`, `gate.py`; memory: `memory_set.py`, `memory.py` |
| `tests/` | [`tests/CODEMAP.md`](tests/CODEMAP.md) |
| `docs/` | [`docs/CODEMAP.md`](docs/CODEMAP.md) |
| `ios/` | [`ios/CODEMAP.md`](ios/CODEMAP.md) |
| `alembic/` | [`alembic/CODEMAP.md`](alembic/CODEMAP.md) |
| `.github/` | [`.github/CODEMAP.md`](.github/CODEMAP.md) |
| `.agents/`, `.claude/` (skills) | [`.agents/CODEMAP.md`](.agents/CODEMAP.md) |
| `infra/` (optional Terraform modules, Pulumi example) | [`infra/README.md`](infra/README.md) |
| `Dockerfile`, `compose.yaml`, `docker/` (container image) | [`docs/docs/docker.md`](docs/docs/docker.md) |
| `modules/`, `scripts/`, `.semgrep/` | Read directly |

Non-obvious root files: `TECH_SPEC.md` (spec index), `Taskfile.yml` (all dev commands), `hatch_build.py` (wheel bundles migrations and frontend).
