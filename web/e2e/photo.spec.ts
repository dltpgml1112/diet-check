import { expect, test, type Page } from '@playwright/test';
import { readFileSync } from 'node:fs';

const PHOTO = 'public/samples/banaba.jpg';
const mark = (page: Page, order: number) => page.locator(`[data-mark="${order}"]`);
const detail = (page: Page, order: number) => page.getByRole('region', { name: `문구 ${order} 검토 결과` });

async function shoot(page: Page) {
  await page.goto('/');
  await page.getByTestId('album').setInputFiles(PHOTO);
  await expect(page.getByRole('heading', { name: '문구 5개를 골랐습니다' })).toBeVisible({ timeout: 25_000 });
}

async function review(page: Page) {
  await page.getByRole('button', { name: '제품 확인하기' }).click();
  await page.waitForURL(/\/reviews\//);
  await page.getByRole('radio', { name: /대xx약/ }).check();
  await page.getByRole('button', { name: '고른 제품으로 검토' }).click();
  await expect(page.getByRole('heading', { name: '광고 원문' })).toBeVisible();
}

test('찍은 사진에서 문구를 고르고 그 자리에서 판정과 근거를 연다', async ({ page }) => {
  await shoot(page);
  await expect(page.getByLabel('제품명')).toHaveValue('바나바잎추출물');
  await review(page);

  await mark(page, 1).click();
  await expect(mark(page, 1)).toHaveAccessibleName('인정 범위보다 넓음: 혈당을 낮추는 데 도움을 줄 수 있어요');
  await expect(detail(page, 1).getByText('조건이 달라짐')).toBeVisible();
  await expect(detail(page, 1).locator('mark').first()).toHaveText('(1) 식후 혈당상승 억제에 도움을 줄 수 있음');
  await expect(mark(page, 1)).toBeInViewport();

  // 표시는 사진 속 그 글자 위에 있다. 예시 사진의 첫 문구는 왼쪽 위, 마지막 문구는 아래쪽이다.
  // 시트가 열리며 화면이 움직이는 중이라 한 번에 잰다.
  const place = await page.evaluate(() => {
    const photo = document.querySelector('figure img')!.getBoundingClientRect();
    const marks = [...document.querySelectorAll('[data-mark]')].map((el) => el.getBoundingClientRect());
    return marks.map((m) => ({ x: (m.x - photo.x) / photo.width, y: (m.y - photo.y) / photo.height }));
  });
  expect(place[0].y).toBeCloseTo(0.196, 1);
  expect(place[4].y).toBeCloseTo(0.72, 1);
  expect(place[0].x).toBeCloseTo(0.126, 1);
});

test('사진에서 누르면 문구가 빠지고 잘못 읽은 글자는 고쳐 넣는다', async ({ page }) => {
  await shoot(page);
  await page.getByRole('checkbox', { name: '임상으로 입증된 효과' }).click();
  await expect(page.getByRole('heading', { name: '문구 4개를 골랐습니다' })).toBeVisible();
  await page.getByRole('textbox', { name: '광고 문구' }).nth(1).fill('2주 만에 5kg 감량');
  await page.getByRole('button', { name: '문구 직접 적기' }).click();
  await page.getByRole('textbox', { name: '광고 문구' }).last().fill('먹기만 해도 빠져요');
  await review(page);

  await expect(page.locator('[data-mark]')).toHaveCount(5);
  // 사진에 없는 문구는 사진 아래에 따로 놓인다.
  await page
    .getByRole('list', { name: '직접 적은 문구' })
    .getByRole('button', { name: /먹기만 해도 빠져요/ })
    .click();
  await expect(detail(page, 5)).toBeVisible();
});

test('사진은 이 기기에만 남고 다른 기기에서는 글로 열린다', async ({ page, context, browser }) => {
  await shoot(page);
  await review(page);
  await page.reload();
  await expect(mark(page, 1)).toBeVisible();

  const other = await browser.newContext({ storageState: { cookies: await context.cookies(), origins: [] } });
  const opened = await other.newPage();
  await opened.goto(page.url());
  await expect(opened.locator('[data-claim="1"]')).toBeVisible();
  await expect(opened.locator('[data-mark]')).toHaveCount(0);
  await other.close();

  const review1 = page.url();
  await page.goto('/history');
  await page.getByRole('button', { name: '사진 지우기' }).click();
  await expect(page.getByText('이 기기에 남은 광고 사진을 지웠습니다.')).toBeVisible();
  await page.goto(review1);
  await expect(page.locator('[data-claim="1"]')).toBeVisible();
  await expect(page.locator('[data-mark]')).toHaveCount(0);
});

test('기기에 남는 사진은 최근 30건까지다', async ({ page }) => {
  await shoot(page);
  await page.evaluate(async () => {
    const db = await new Promise<IDBDatabase>((done) => {
      const request = indexedDB.open('dietcheck', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('photos');
      request.onsuccess = () => done(request.result);
    });
    const store = db.transaction('photos', 'readwrite').objectStore('photos');
    for (let i = 0; i < 40; i++) store.put({ shots: [], placed: [], savedAt: i }, `old-${i}`);
    await new Promise((done) => (store.transaction.oncomplete = done));
    db.close();
  });
  await review(page);
  const keys = await page.evaluate(async () => {
    const db = await new Promise<IDBDatabase>((done) => {
      const request = indexedDB.open('dietcheck', 1);
      request.onsuccess = () => done(request.result);
    });
    const request = db.transaction('photos').objectStore('photos').getAllKeys();
    return new Promise<string[]>((done) => (request.onsuccess = () => done(request.result.map(String))));
  });
  expect(keys).toHaveLength(30);
  expect(keys).not.toContain('old-10');
  expect(keys).toContain('old-39');
});

test('글자가 없거나 사진이 아니면 이유를 보이고 다시 찍게 한다', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('album').setInputFiles({ name: 'a.jpg', mimeType: 'image/jpeg', buffer: Buffer.from('x') });
  await expect(page.getByRole('alert').filter({ hasText: '사진을 열지 못했습니다' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '광고를 찍어 보세요' })).toBeVisible();

  await page.route('**/api/v1/photos', (route) =>
    route.fulfill({ status: 422, json: { error: { code: 'NO_TEXT', message: '사진에서 글자를 찾지 못했습니다.' } } }),
  );
  await page.getByTestId('album').setInputFiles({ name: 'b.jpg', mimeType: 'image/jpeg', buffer: readFileSync(PHOTO) });
  await expect(page.getByRole('heading', { name: '검토할 문구를 골라 주세요' })).toBeVisible();
  await expect(page.getByRole('button', { name: '제품 확인하기' })).toBeDisabled();
});
