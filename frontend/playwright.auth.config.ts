import { defineConfig } from '@playwright/test';
import base from './playwright.config';
export default defineConfig({
  ...base,
  testDir: './tests/e2e-auth',
  outputDir: 'test-results-auth',
  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report-auth', open: 'never' }],
  ],
  webServer: {
    command: 'npm run dev -- --port 5173 --strictPort',
    url: 'http://127.0.0.1:5173',
    reuseExistingServer: false,
    env: {
      VITE_COGNITO_AUTHORITY:
        'https://cognito-idp.us-west-1.amazonaws.com/us-west-1_TestPool',
      VITE_COGNITO_DOMAIN:
        'https://restropilot-test.auth.us-west-1.amazoncognito.com',
      VITE_COGNITO_CLIENT_ID: 'testclient',
      VITE_API_BASE_URL: 'http://127.0.0.1:8000/api/v1',
      VITE_AUTHENTICATED_LOW_STOCK: 'true',
    },
  },
});
