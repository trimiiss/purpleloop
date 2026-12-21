# Architecture

This document grows with the code. It currently covers only what exists: the project skeleton.

## Current state

```mermaid
flowchart LR
    Browser --> Frontend[Next.js dashboard]
    Client[API client] --> API[FastAPI backend]
    API --> DB[(SQLite locally, Postgres in production)]
```

The dashboard is a static placeholder and does not call the API yet.

## Decisions so far

| Decision | Reason |
|---|---|
| Async SQLAlchemy with one `DATABASE_URL` | The same code runs on SQLite for local work and Postgres in production. |
| Alembic reads its URL from `app.config` | There is one place to configure the database. |
| Guard fails closed by default | An error in the policy engine must not let a tool call through. |

## To be written

- System overview, guard decision flow and learning loop diagrams
- Failure modes and how each is handled
