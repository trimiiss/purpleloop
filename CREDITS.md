# Credits

Direct dependencies and adapted material. Update this file whenever a dependency is added. Exact versions are pinned in `backend/uv.lock` and `frontend/pnpm-lock.yaml`.

## Backend

| Package | License | Used for |
|---|---|---|
| FastAPI | MIT | HTTP API |
| Uvicorn | BSD-3-Clause | Web server |
| Pydantic, pydantic-settings | MIT | Typed models and configuration |
| LiteLLM | MIT | Access to LLM providers other than OpenAI, model prices |
| SQLAlchemy | MIT | Database access |
| Alembic | MIT | Database migrations |
| aiosqlite | MIT | SQLite driver |
| asyncpg | Apache-2.0 | Postgres driver |
| pytest | MIT | Tests |
| pytest-asyncio | Apache-2.0 | Async tests |
| HTTPX | BSD-3-Clause | Calls to OpenAI, API tests, recording the demo |
| Ruff | MIT | Linting and formatting |
| mypy | MIT | Type checking |

The backend also uses PyYAML (MIT) for policies and attacks, and python-dotenv (BSD-3-Clause) to load `.env`.

## SDK

| Package | License | Used for |
|---|---|---|
| HTTPX | BSD-3-Clause | Calls to the firewall |
| Hatchling | MIT | Packaging |
| anthropic | MIT | Only in the tool-loop example |
| openai-agents, openai | MIT, Apache-2.0 | Only in the triage example and its test |

## Frontend

| Package | License | Used for |
|---|---|---|
| Next.js, eslint-config-next | MIT | Web framework and its lint rules |
| React, React DOM | MIT | User interface |
| Recharts | MIT | Charts |
| Bricolage Grotesque (Google Fonts) | OFL-1.1 | Font of the headings |
| Inter (Google Fonts) | OFL-1.1 | Text in the preview image for shared links |
| Tailwind CSS, @tailwindcss/turbopack | MIT | Styling |
| TypeScript | Apache-2.0 | Type checking |
| ESLint | MIT | Linting |
| Playwright | Apache-2.0 | Browser test |
| @types/node, @types/react, @types/react-dom | MIT | Type definitions |

## AI models

The models are called over the providers' public APIs, under the providers' terms.

| Model | Provider | Used for |
|---|---|---|
| gpt-4o-mini | OpenAI | The agents, the red team, the firewall's intent check, the judge and the rule writer, in the live lab and in the main results |
| gemini-3.5-flash-lite | Google | RefundBot in the test with a second model |

## Tools and images

- uv and pnpm for package management
- Docker images: `python`, `node`, `postgres` and `ghcr.io/astral-sh/uv`

## Submission video

The narrator is an AI voice. The music and sound effects are computed from code written for this video, so they contain no outside samples.

| Tool | License | Used for |
|---|---|---|
| Kokoro-82M, voice `af_heart` | Apache-2.0 | Narration |
| kokoro-onnx | MIT | Runs the voice model locally |
| faster-whisper with Whisper `base.en` | MIT | Timing of the subtitles, check that the voice is easy to understand |
| NumPy | BSD-3-Clause | Music, sound effects and mix |
| python-soundfile | BSD-3-Clause | Reads and writes audio files |
| Playwright | Apache-2.0 | Films the dashboard and draws each frame |
| FFmpeg with x264 | GPL-2.0-or-later | Video and audio encoding |
| Bricolage Grotesque | OFL-1.1 | Headings |

## Adapted material

- `frontend/` was generated with `create-next-app` (MIT), then edited.
- `backend/app/db/migrations/` follows the structure of Alembic's async template (MIT).

## AI assistance

Built with help from Claude Code.
