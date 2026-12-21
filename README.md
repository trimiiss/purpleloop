# PurpleLoop

An attack-and-defend lab for AI agents.

Companies are giving AI agents access to email, files and payments, but it is hard to prove those agents resist prompt injection and tool misuse. PurpleLoop is designed to:

1. **Attack** an AI agent with an adaptive red team.
2. **Defend** it with a firewall that inspects every tool call before it runs.
3. **Learn** from each successful attack: it becomes a new firewall rule and a regression test, checked against normal tasks so that security does not quietly break usefulness.

Attacks only run against the bundled demo agents, in a fictional company with mock tools. See [RESPONSIBLE_USE.md](RESPONSIBLE_USE.md).

## Status

Early build. The project skeleton is in place; the attack, defend and learn components are not implemented yet.

| Area | State |
|---|---|
| Repo layout, configuration, database wiring, health endpoint | Done |
| Database tables, event bus, LLM wrapper, sandbox world | Not started |
| Demo agents, judge, firewall, red team, learning loop | Not started |
| Dashboard | Placeholder page |
| Metrics | Not measured |

## Quickstart

With Docker:

```bash
docker compose up --build
```

- Dashboard: http://localhost:3000
- API health check: http://localhost:8000/health
- API docs: http://localhost:8000/docs

Without Docker you need [uv](https://docs.astral.sh/uv/), Node.js 24 and pnpm. The backend uses a local SQLite file by default.

```bash
# Terminal 1
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload

# Terminal 2
cd frontend
pnpm install
pnpm dev
```

To change settings, copy `.env.example` to `.env` in the repo root. Never commit `.env`.

## Checks

```bash
cd backend
uv run pytest
uv run ruff check .
uv run mypy app

cd ../frontend
pnpm lint
pnpm build
```

## Layout

| Path | Contents |
|---|---|
| `backend/app/` | FastAPI app and all agent logic |
| `sdk/purpleloop_guard/` | Guard SDK for protecting other agents' tools |
| `frontend/` | Next.js dashboard |
| `docs/` | Architecture, evaluation method and demo script |

Dependencies are credited in [CREDITS.md](CREDITS.md).
