const { defineConfig } = require('@playwright/test');
const port = Number(process.env.KIWI_QA_PORT || 18741);
const origin = `http://127.0.0.1:${port}`;

module.exports = defineConfig({
  testMatch: 'quote.spec.cjs',
  workers: 1,
  retries: 0,
  forbidOnly: true,
  use: { baseURL: origin, channel: 'chrome', trace: 'retain-on-failure' },
  webServer: { command: `python3 -B app.py --port ${port}`, url: origin, reuseExistingServer: false },
  reporter: 'list',
  outputDir: process.env.KIWI_QA_RESULTS || 'test-results',
});
