/**
 * README 의 처리 흐름 그림을 그린다. 서비스를 띄우지 않아도 된다.
 * 검색어, 걸린 사유, 시간은 2026-12-04 에 gemini-3.5-flash-lite 로 돌린 실행 기록(docs/images/trace.png)의 값이다.
 *
 *   npx tsx tools/flow-diagram.mts
 */
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from '@playwright/test';

const OUT = process.env.OUT_DIR ?? join(process.cwd(), '..', 'docs', 'images');
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL ?? 'chrome' });

for (const [name, width] of [
  ['flow.png', 1000],
  ['flow-mobile.png', 420],
] as const) {
  const page = await browser.newPage({ viewport: { width, height: 900 }, deviceScaleFactor: 2 });
  await page.goto(pathToFileURL(join(process.cwd(), 'tools', 'flow-diagram.html')).href);
  await page.locator('body[data-ready]').waitFor();
  await page.locator('body').screenshot({ path: join(OUT, name), omitBackground: true });
}
await browser.close();
