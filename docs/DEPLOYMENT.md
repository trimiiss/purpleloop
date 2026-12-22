# Deployment

Backend on Render, dashboard on Vercel, database on Supabase.

The dashboard also works alone. Without `NEXT_PUBLIC_API_URL`, or when the backend does not answer within 4 seconds, it plays the recording in `frontend/public/demo.json` and says so on every page. A free Render server that has gone to sleep therefore shows the demo first, with a button to try the live lab again. While the lab is live, visitors can still choose the recording with **Watch the guided demo**.

To record it again with real models, run this in `backend/`. It works in a throwaway database, calls the models in `.env` and costs money:

```bash
uv run python -m app.cli record-demo --attacks authority-02-act email-01 --mutate multi-04
```

## 1. Database

Create a Supabase project and copy the **session pooler** connection string. Change its start to `postgresql+asyncpg://`. The transaction pooler does not work with the prepared statements that asyncpg uses.

Tables are created by the backend on start. The API is the only client of this database, so turn off the Data API in the Supabase project settings. Otherwise the tables may be readable with the public key.

## 2. Backend

In Render, create a Blueprint from this repository. It reads `render.yaml` and asks for:

| Variable | Value |
|---|---|
| `DATABASE_URL` | From step 1 |
| `CORS_ORIGINS` | `["https://<your-dashboard>.vercel.app"]` |
| `MODEL_TARGET`, `MODEL_RED`, `MODEL_GUARD`, `MODEL_JUDGE` | LiteLLM model names |
| `OPENAI_API_KEY` | For another provider, change this name in `render.yaml` |
| `API_TOKEN` | Leave empty to let every visitor start runs |

Visitors who start runs spend your money. `DAILY_MAX_COST_USD` limits this per day, but the count starts again when the server restarts, so also set a spending limit at the model provider. With `API_TOKEN` set, visitors without the token can still play recorded runs.

## 3. Dashboard

Import the repository in Vercel with `frontend` as the root directory, and set `NEXT_PUBLIC_API_URL` to the Render URL. It is built into the pages, so redeploy after changing it.

## 4. Check

1. `https://<backend>/health` answers `{"status":"ok","database":"ok"}`.
2. The Arena shows no warning about missing models.
3. An attack runs and appears live. If the page stays on "Running…", `CORS_ORIGINS` is usually wrong.
