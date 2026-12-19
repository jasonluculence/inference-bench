const { defineConfig } = require("@playwright/test");
module.exports = defineConfig({
  testMatch: "browser.spec.cjs",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8755",
    launchOptions: process.env.LOCAL_CHROME ? { channel: "chrome" } : {},
  },
  webServer: [{ command:"python stream_fixture.py", port:8963, host:"127.0.0.1" },{
    command: "python -m uvicorn server:app --port 8755",
    url: "http://127.0.0.1:8755/api/health",
    env: { BENCH_PORT:"8963", APP_DB: `local/browser-${process.pid}-${Date.now()}.db`, DATABASE_URL: "" },
  }],
});
