// Browser tests for the built site. globalSetup builds web/dist; serve.py serves it under
// /MechanicsCanvas/, as on GitHub Pages.
const {defineConfig, devices} = require("@playwright/test");

const PYTHON = process.env.PYTHON || "python3";
// Several runs at the same time need a PORT each, and BUILT=1 after building once.
const PORT = Number(process.env.PORT) || 8791;

module.exports = defineConfig({
  testDir: ".",
  testMatch: "*.spec.js",
  globalSetup: process.env.BUILT ? undefined : require.resolve("./global-setup.js"),
  outputDir: `test-results/${PORT}`,
  timeout: 45_000,
  expect: {timeout: 20_000},
  workers: process.env.CI ? 2 : 3,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}/MechanicsCanvas/`,
    trace: "retain-on-failure",
    // offline.spec.js turns it back on.
    serviceWorkers: "block",
  },
  projects: [{name: "chromium", use: {...devices["Desktop Chrome"]}}],
  webServer: {
    command: `"${PYTHON}" serve.py --port ${PORT}`,
    port: PORT,
    reuseExistingServer: false,
    stdout: "ignore",
    stderr: "pipe",
  },
});
