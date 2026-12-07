import { expect, test, type Page } from '@playwright/test';

const claim = (page: Page, order: number) => page.locator(`[data-claim="${order}"]`);
const detail = (page: Page, order: number) => page.getByRole('region', { name: `문구 ${order} 검토 결과` });

async function openCase(page: Page, title: string) {
  await page.goto('/');
  await page.getByRole('button', { name: title }).click();
  await page.waitForURL(/\/reviews\//);
}

async function reviewed(page: Page, title: string) {
  await openCase(page, title);
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();
  await expect(page.getByRole('heading', { name: '광고 원문' })).toBeVisible();
}

test('제품을 확인하고 문구를 누르면 판정과 근거 구절이 이어서 열린다', async ({ page, context }) => {
  await openCase(page, '인정 범위를 넘는 문구 찾기');
  await expect(page.getByRole('heading', { name: '가르시니아캄보지아', level: 1 })).toBeVisible();
  await expect(page.getByText('신고번호')).toBeVisible();
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();

  await claim(page, 3).click();
  const result = detail(page, 3);
  await expect(result.getByText('인정 범위보다 넓음')).toBeVisible();
  await expect(result.getByText('근거 없는 수치')).toBeVisible();
  await expect(claim(page, 3).locator('mark')).toHaveText('-5kg');
  // 하이라이트한 구절은 신고 원문에서 그대로 잘라 낸 것이다.
  await expect(result.locator('mark').first()).toHaveText(
    '탄수화물이 지방으로 합성되는 것을 억제하여 체지방 감소에 도움을 줄 수 있음',
  );
  await expect(result.getByText(/2026\.12\.04 기준/).first()).toBeVisible();

  // 원문 링크는 이 제품의 신고번호로 바로 열린다. 외부 응답은 막아 두고 주소만 본다.
  const link = result.getByRole('link', { name: '원문 열기' }).first();
  await context.route(/foodsafetykorea\.go\.kr/, (route) =>
    route.fulfill({ body: '{}', contentType: 'application/json' }),
  );
  const [source] = await Promise.all([context.waitForEvent('page'), link.click()]);
  await expect(source).toHaveURL(/foodsafetykorea\.go\.kr\/.*PRDLST_REPORT_NO=200700170352222/);
});

test('구절과 근거를 잇는 선은 넓은 화면에서만 그린다', async ({ page, isMobile }) => {
  await reviewed(page, '인정 범위를 넘는 문구 찾기');
  if (isMobile) {
    await expect(page.getByRole('region', { name: /검토 결과/ })).toHaveCount(0);
    await claim(page, 2).click();
    await expect(detail(page, 2)).toBeInViewport();
    await expect(claim(page, 2)).toBeInViewport();
    await detail(page, 2).getByRole('button', { name: '닫기' }).click();
    await expect(page.getByRole('region', { name: /검토 결과/ })).toHaveCount(0);
    await expect(claim(page, 2)).toBeFocused();
  } else {
    await expect(detail(page, 2)).toBeVisible();
    await expect(page.locator('svg[data-thread-lines] path').first()).toBeVisible();
    await claim(page, 2).focus();
    await page.keyboard.press('ArrowDown');
    await expect(detail(page, 3)).toBeVisible();
    await expect(claim(page, 3)).toBeFocused();
  }
});

test('이름이 같은 제품은 고르기 전까지 판정하지 않는다', async ({ page }) => {
  await openCase(page, '이름이 같은 제품 고르기');
  await expect(page.getByRole('heading', { name: /신고 제품이 8개 있습니다/ })).toBeVisible();
  await expect(page.getByText('문구 3개는 보류합니다')).toBeVisible();
  await expect(page.getByRole('button', { name: '고른 제품으로 검토' })).toBeDisabled();

  await page.getByRole('radio', { name: /\(주\)허xx어/ }).check();
  await page.getByRole('button', { name: '고른 제품으로 검토' }).click();
  await expect(page.getByText('(주)허xx어, 신고번호 20040015162233')).toBeVisible();
  await claim(page, 2).click();
  await expect(detail(page, 2).locator('mark').first()).toContainText(/배변활동|유산균/);
});

test('신고 제품을 찾지 못하면 전부 보류하고 이름을 고쳐 다시 찾는다', async ({ page }) => {
  await openCase(page, '신고 제품을 찾지 못할 때');
  await expect(page.getByRole('heading', { name: /신고 제품을 찾지 못했습니다/ })).toBeVisible();
  await expect(page.getByText('자는 동안 지방이 사라집니다')).toBeVisible();
  await expect(page.getByText('인정 범위보다 넓음')).toHaveCount(0);

  await page.getByLabel('제품명').fill('가르시니아캄보지아');
  await page.getByLabel('제조사 (선택)').fill('코xxxx비티');
  await page.getByRole('button', { name: '같은 문구로 다시 찾기' }).click();
  await expect(page.getByRole('button', { name: '이 제품으로 문구 검토' })).toBeVisible();
  await expect(page.getByText('누적 판매 1위')).toBeVisible();
});

test('인정 기능성이 비어 있으면 근거 부족으로 보류한다', async ({ page }) => {
  await openCase(page, '근거가 비어 있는 제품');
  await expect(page.getByText('신고 자료에 인정 기능성이 비어 있습니다')).toBeVisible();
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();
  await claim(page, 1).click();
  await expect(detail(page, 1).getByText('보류', { exact: true }).first()).toBeVisible();
  await expect(detail(page, 1).getByRole('heading', { name: '연결된 근거 없음' })).toBeVisible();
});

test('검토가 끊기면 이유를 보이고 다시 시도할 수 있다', async ({ page }) => {
  await openCase(page, '빠진 조건과 바뀐 역할 찾기');
  await page.route('**/api/v1/reviews/*/runs', (route) => route.abort(), { times: 1 });
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();
  await expect(page.getByRole('alert').filter({ hasText: '서버에 연결하지 못했습니다' })).toBeVisible();
  await page.getByRole('button', { name: '다시 시도' }).click();
  await claim(page, 2).click();
  await expect(detail(page, 2).getByText('인정 범위보다 넓음')).toBeVisible();
});

test('담당자 판정을 저장하면 다시 열어도 남아 있고 이력에 잡힌다', async ({ page }) => {
  await reviewed(page, '인정 범위를 넘는 문구 찾기');
  await claim(page, 5).click();
  const result = detail(page, 5);
  await result.getByText('넓음', { exact: true }).click();
  await result.getByLabel('고친 문구').fill('인체적용시험 자료는 상세 페이지에서 확인하세요');
  await result.getByLabel('메모 (선택)').fill('시험 보고서 확인 전');
  await result.getByRole('button', { name: '판정 저장' }).click();
  await expect(result.getByRole('button', { name: '판정 추가' })).toBeVisible();

  await page.reload();
  await expect(async () => {
    await claim(page, 5).click();
    await expect(detail(page, 5).getByText('시험 보고서 확인 전')).toHaveCount(1, { timeout: 500 });
  }).toPass();
  // 모델의 판정은 그대로 남는다.
  await expect(detail(page, 5).getByText('신고 자료로 답할 수 없음')).toBeVisible();

  await page.getByRole('link', { name: '검토 이력', exact: true }).click();
  await page.waitForURL(/\/history/);
  await expect(page.getByRole('listitem').filter({ hasText: '사람 판정 1' })).toHaveCount(1);
});

test('같은 문구를 다른 방식으로 돌려 나란히 본다', async ({ page }) => {
  await reviewed(page, '인정 범위를 넘는 문구 찾기');
  await page.getByRole('button', { name: /^규칙/ }).click();
  await expect(page.getByRole('button', { name: '규칙', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await claim(page, 2).click();
  await expect(detail(page, 2).getByText('Multi-Agent 넓음')).toBeVisible();
});

test('제품명과 문구를 직접 넣어 검토한다', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('제품명').fill('바나바잎 추출물');
  await page.getByLabel('제조사 (선택)').fill('이xx스');
  await page.getByLabel('광고 문구').fill('혈당을 낮추는 데 도움을 줄 수 있어요');
  await page.getByRole('button', { name: '제품 확인하기' }).click();
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();
  await claim(page, 1).click();
  await expect(detail(page, 1).getByText('조건이 달라짐')).toBeVisible();
});

test('좁은 화면에서도 가로로 넘치지 않는다', async ({ page }) => {
  for (const path of ['/', '/history']) {
    await page.goto(path);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  }
  await reviewed(page, '인정 범위를 넘는 문구 찾기');
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
});
