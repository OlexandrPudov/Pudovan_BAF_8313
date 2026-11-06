// Конфігурація Playwright Test для збережених UI-наборів 1С.
// Запуск: npm run test:ui
// Адреса веб-клієнта береться зі змінної ONEC_URL (наприклад http://127.0.0.1:8081/demobas).
import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.ONEC_URL ?? '';
const headed = process.env.ONEC_HEADED === '1';

export default defineConfig({
  testDir: './tests/ui',
  // 1С-веб-клієнт повільний на старті, тому таймаути щедрі
  timeout: 180_000,
  expect: { timeout: 30_000 },
  fullyParallel: false, // сеанс 1С один, паралельні вкладки заважають одна одній
  workers: 1,
  retries: 0,
  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report', open: 'never' }],
  ],
  outputDir: 'test-results',
  use: {
    baseURL: baseURL || undefined,
    headless: !headed,
    viewport: { width: 1600, height: 1000 },
    locale: 'uk-UA',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
    ignoreHTTPSErrors: true,
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1600, height: 1000 } },
    },
  ],
});
