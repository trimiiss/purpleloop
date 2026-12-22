# PurpleLoop

An attack-and-defend lab for AI agents.

Companies are giving AI agents access to email, files and payments. Those agents also read text written by strangers, and a hidden instruction in one email can be enough to make them leak a file. PurpleLoop:

1. **Attacks** an AI agent with a library of attacks and an AI red team that rewrites whatever gets blocked.
2. **Defends** it with a firewall that checks every tool call before it runs.
3. **Learns** from each successful attack. It proposes a firewall rule and accepts it only if the attack stops working and normal tasks still succeed.

Attacks only run against the bundled demo agents, in a fictional company with mock tools. See [RESPONSIBLE_USE.md](RESPONSIBLE_USE.md).

## What is different

- **Provenance.** The firewall knows where each piece of text came from. An email address that a stranger wrote cannot become a recipient unless the user asked for it.
- **An isolated intent check.** The model that judges whether an action fits the request sees only the user's request and the proposed action. It never reads the email or file that the attacker wrote.
- **Rules with evidence.** Each learned rule is replayed against past attacks and a suite of normal tasks, then tested against new mutations. Rejected rules are kept with the reason.

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) explains how it works, with diagrams and known limits.

## Results

<!-- results:start -->
**Not measured yet.** No evaluation has been run against real models. Run `python -m app.cli eval` and then `python -m app.cli report` to fill this in.
<!-- results:end -->

The method is in [docs/EVALUATION.md](docs/EVALUATION.md).

## Quickstart

Copy `.env.example` to `.env`, then set the four models and your provider's API key. Never commit `.env`. Without models the dashboard opens, but it cannot start live runs.

With Docker:

```bash
docker compose up --build
```

Without Docker you need [uv](https://docs.astral.sh/uv/), Node.js 24 and pnpm. The backend uses a local SQLite file by default.

```bash
# Terminal 1
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app

# Terminal 2
cd frontend
pnpm install
pnpm dev
```

Open http://localhost:3000. The API documentation is at http://localhost:8000/docs.

If the dashboard cannot reach a backend, it plays a built-in recording of the real system and says so on every page. The recording in this repository was made with scripted stand-ins for the AI models. It shows how the parts work together and is not a result.

To use every feature without an API key, replace the last backend command with `uv run python tests/serve_stub.py`. It runs everything with scripted stand-ins for the models and sample data. Those results mean nothing and are labelled as test data.

## Command line

```bash
cd backend
uv run python -m app.cli list
uv run python -m app.cli attack email-01 --guard off
uv run python -m app.cli red-team mailpilot --guard static
uv run python -m app.cli learn <run id>
uv run python -m app.cli eval --target mailpilot --guard off static full --seeds 3
uv run python -m app.cli report
uv run python -m app.cli record-demo --attacks email-01 --mutate url-01
```

`record-demo` replaces the recording built into the dashboard. All of these except `list` and `report` call real models and cost money. Limits per run, per day and per evaluation are in `.env` and in the `eval` options.

## Protect your own agent

```python
from purpleloop_guard import Guard, guarded

guard = Guard.from_url("http://localhost:8000", internal_domains=["acme.example"])

@guarded(guard, risk="high", sensitive_args=["to", "body"])
def send_email(to: str, subject: str, body: str): ...
```

[sdk/examples/triage_agent/](sdk/examples/triage_agent/) protects an agent that is not part of PurpleLoop: a GitHub-style issue assistant on the OpenAI Agents SDK. A stranger's issue tells it to hand out admin rights and to post a deploy secret. The firewall stops both, and the agent's own file stays unchanged. [backend/tests/test_sdk_agent.py](backend/tests/test_sdk_agent.py) checks this against the real firewall with a scripted agent model.

See [sdk/README.md](sdk/README.md) for how to give the firewall context.

## Checks

```bash
cd backend
uv run pytest
uv run ruff check . ../sdk
uv run mypy app
uv run pytest -c ../sdk/pyproject.toml --rootdir ../sdk ../sdk/tests

cd ../frontend
pnpm lint
pnpm exec playwright install chromium
pnpm test:e2e
```

Tests use scripted models and cost nothing.

## Status

| Area | State |
|---|---|
| Sandbox, demo agents, judge, firewall, red team, learning loop | Done, tested with scripted models |
| Dashboard, guard SDK, evaluation runner | Done, tested with scripted models |
| Built-in demo without a backend, SDK on a separate agent | Done, with scripted models |
| Runs with real models, measured results | Not done |
| Live deployment | Not done, prepared in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |

## Layout

| Path | Contents |
|---|---|
| `backend/app/` | API and all agent logic |
| `sdk/` | Guard SDK for other agents |
| `frontend/` | Dashboard and browser test |
| `docs/` | Architecture, evaluation, deployment and demo script |

Released under the [MIT License](LICENSE). Dependencies are credited in [CREDITS.md](CREDITS.md).
