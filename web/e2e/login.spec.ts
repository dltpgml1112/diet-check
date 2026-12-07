import { expect, test } from '@playwright/test';

const user = process.env.E2E_USER ?? '';
const password = process.env.E2E_PASSWORD ?? '';

test.skip(!user || !password, 'E2E_USER 와 E2E_PASSWORD 를 주면 돈다');

test('로그인한 담당자의 검수는 로그아웃하면 보이지 않는다', async ({ page, isMobile }) => {
  await page.goto('/history');
  await page.getByRole('main').getByRole('link', { name: '로그인' }).click();
  await page.locator('input[name=username]').fill(user);
  await page.locator('input[name=password]').fill(password);
  await page.getByRole('button', { name: '로그인' }).click();
  await page.waitForURL(/\/history/);
  await page.goto('/');

  // 세션 인증에서는 쓰기 요청마다 CSRF 토큰이 있어야 한다.
  await page.getByRole('button', { name: '인정 범위를 넘는 문구 찾기' }).click();
  await page.getByRole('button', { name: '이 제품으로 문구 검토' }).click();
  await page.locator('[data-claim="2"]').click();
  await page.getByRole('button', { name: '판정 저장' }).click();
  await expect(page.getByRole('region', { name: '문구 2 검토 결과' }).getByText(`${user},`)).toBeVisible();

  const saved = page.url();
  if (isMobile) await page.context().clearCookies();
  else {
    await page.getByRole('button', { name: '로그아웃' }).click();
    await expect(page.getByRole('link', { name: '로그인' })).toBeVisible();
  }
  await page.goto(saved);
  await expect(page.getByRole('heading', { name: '검수를 찾을 수 없습니다' })).toBeVisible();
});
