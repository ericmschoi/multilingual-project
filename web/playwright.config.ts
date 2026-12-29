import { defineConfig, devices } from "@playwright/test";

// Own ports and an own data folder, so a running app and its recordings are never touched.
const web = "http://127.0.0.1:3100";
const api = "http://127.0.0.1:8100";
const env = {
  API_URL: api,
  PORT: "3100",
  DUB_API_PORT: "8100",
  DUB_API_ORIGINS: web,
  DUB_CONFIG: "pipeline/config/fake.yaml",
  DUB_DATA_DIR: "data/e2e",
  DUB_CONSENT_STATEMENT: "오늘은 정말 좋은 날입니다.",
};
const start = "npm run start";

export default defineConfig({
  testDir: "e2e",
  // The API runs one job at a time, and later tests use what earlier ones made. Files run in
  // alphabetical order; dubbing.spec.ts comes first because it starts with an empty app.
  workers: 1,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 30_000 },
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: web,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    launchOptions: {
      // Optional: a Chromium that is already installed.
      executablePath: process.env.CHROMIUM_PATH,
    },
  },
  webServer: [
    {
      command: "rm -rf data/e2e && uv run python scripts/fake_recordings.py && uv run python -m dub_api",
      cwd: "..",
      url: `${api}/api/health`,
      env,
      timeout: 120_000,
    },
    {
      // The address of the API is fixed when the app is built.
      command: process.env.CI ? start : `npm run build && ${start}`,
      url: web,
      env,
      timeout: 240_000,
    },
  ],
});
