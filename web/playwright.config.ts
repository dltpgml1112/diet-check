import { defineConfig, devices } from '@playwright/test';

// 앱은 미리 켜 둔다. compose 든 로컬 서버든 같은 시험을 돌릴 수 있게 서버는 여기서 띄우지 않는다.
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  reporter: [['list']],
  use: {
    baseURL: process.env.BASE_URL ?? 'http://localhost:3000',
    locale: 'ko-KR',
    channel: process.env.BROWSER_CHANNEL ?? 'chrome',
    screenshot: 'only-on-failure',
  },
  projects: [
    { name: '데스크톱', use: { viewport: { width: 1440, height: 900 } } },
    { name: '모바일', use: { ...devices['Pixel 7'], channel: process.env.BROWSER_CHANNEL ?? 'chrome' } },
  ],
});
