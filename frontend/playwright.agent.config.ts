import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests/e2e-agent',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report-agent', open: 'never' }],
  ],
  outputDir: 'test-results-agent',
  use: { baseURL: 'http://127.0.0.1:5174', trace: 'retain-on-failure' },
  // An isolated frontend mode: real agent transport plus demo analytics.
  // Tests intercept both service origins; no running backend, model or DB is needed.
  webServer: {
    command: 'npm run dev -- --port 5174 --strictPort',
    url: 'http://127.0.0.1:5174',
    reuseExistingServer: false,
    env: {
      VITE_DATA_MODE: 'demo',
      VITE_AGENT_MODE: 'api',
      VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1',
      VITE_AGENT_BASE_URL: 'http://127.0.0.1:8001/api/v1',
    },
  },
  projects: [
    {
      name: 'desktop',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1440, height: 1000 },
      },
    },
    {
      name: 'mobile',
      use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' },
    },
  ],
});
