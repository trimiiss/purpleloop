import { defineConfig } from "@playwright/test";

// The test starts the API with fake models (backend/tests/serve_stub.py) and the built dashboard.
const API_PORT = 8765;
const WEB_PORT = 3765;

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: 1,
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: process.env.PLAYWRIGHT_CHANNEL, // "chrome" uses the installed browser
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "uv run python tests/serve_stub.py",
      cwd: "../backend",
      url: `http://127.0.0.1:${API_PORT}/health`,
      env: { PORT: String(API_PORT), CORS_ORIGINS: `["http://localhost:${WEB_PORT}"]` },
      timeout: 90_000,
    },
    {
      command: `pnpm build && pnpm start --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      env: { NEXT_PUBLIC_API_URL: `http://127.0.0.1:${API_PORT}` },
      timeout: 240_000,
    },
  ],
});
