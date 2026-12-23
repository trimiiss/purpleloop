# Deployment

Backend and dashboard on Vercel as two projects, database on Supabase. All three work on a free plan.

The dashboard also works alone. Without `NEXT_PUBLIC_API_URL`, or when the backend does not answer within 4 seconds, it plays the recording in `frontend/public/demo.json` and says so on every page, with a button to try the live lab again. While the lab is live, visitors can still choose the recording with **Watch the guided demo**.

To record it again with real models, run this in `backend/`. It works in a throwaway database, calls the models in `.env` and costs money:

```bash
uv run python -m app.cli record-demo --attacks authority-02-act email-01 --mutate multi-04
```

## 1. Database

Create a Supabase project and copy the **transaction pooler** connection string (port 6543). Change its start to `postgresql+asyncpg://`. Vercel can start many servers, and this pooler lets them share a few database connections.

The API is the only client of this database. Row level security is on for every table and no policy allows anything, so the public key of the Supabase project reads nothing.

## 2. Backend

Import the repository in Vercel with `backend` as the root directory. Set these variables for **Production** only. A preview deployment with the same `DATABASE_URL` would change the tables of the live backend.

| Variable | Value |
|---|---|
| `DATABASE_URL` | From step 1 |
| `CORS_ORIGINS` | `["https://<your-dashboard>.vercel.app"]` |
| `MODEL_TARGET`, `MODEL_RED`, `MODEL_GUARD`, `MODEL_JUDGE` | LiteLLM model names |
| `OPENAI_API_KEY` | For another provider, use its own variable name |
| `DAILY_MAX_COST_USD` | The most that all visitors together can spend in a day |
| `API_TOKEN` | Leave empty to let every visitor start runs |

Each deployment updates the tables first (`[tool.vercel.scripts]` in `backend/pyproject.toml`). If that fails, the old version stays online.

`backend/vercel.json` sets the region, the time limit of a request, and a call to `/health` every six hours. Supabase pauses a free project that nobody uses, and this call prevents that. Choose the region closest to your database.

Visitors who start runs spend your money. `DAILY_MAX_COST_USD` counts in the database, so all servers share it. It is checked before each model call, so calls that are already running can go a little over it. Also set a spending limit at the model provider. With `API_TOKEN` set, visitors without the token can still play recorded runs.

## 3. Dashboard

Import the repository a second time with `frontend` as the root directory, and set `NEXT_PUBLIC_API_URL` to the address of the backend. It is built into the pages, so redeploy after changing it.

## 4. Check

1. `https://<backend>/health` answers `{"status":"ok","database":"ok"}`.
2. The Arena shows no warning about missing models.
3. An attack runs and appears live. If the page says that the API cannot be reached, `CORS_ORIGINS` is usually wrong.

## Other hosts

`backend/Dockerfile` runs the same API as one server that is always on. It updates the tables when it starts. [docker-compose.yml](../docker-compose.yml) uses it for the local setup.
