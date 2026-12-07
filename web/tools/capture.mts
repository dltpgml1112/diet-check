/**
 * README 에 쓰는 화면을 켜져 있는 서비스에서 찍는다. 카메라 자리에는 예시 사진을 넣는다.
 *
 *   npx tsx tools/capture.mts stills   폰과 데스크톱 화면, 검토 과정. 실제 모델로 띄워 놓고 찍는다
 *   npx tsx tools/capture.mts film     폰 시연 GIF 와 제품 후보 화면. 샘플 모드로 띄워 놓고 찍는다(ffmpeg 필요)
 */
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium, type BrowserContextOptions, type Locator, type Page } from '@playwright/test';

const BASE = process.env.BASE_URL ?? 'http://localhost:3000';
const OUT = process.env.OUT_DIR ?? join(process.cwd(), '..', 'docs', 'images');
const PHOTO = join(process.cwd(), 'public', 'samples', 'banaba.jpg');
const PHONE = { viewport: { width: 390, height: 780 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true };
const DESK = { viewport: { width: 1440, height: 900 } };
const what = process.argv[2];
const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL ?? 'chrome' });
mkdirSync(OUT, { recursive: true });

async function open(options: BrowserContextOptions): Promise<Page> {
  const page = await (await browser.newContext({ ...options, locale: 'ko-KR' })).newPage();
  // 셔터를 누르면 폰에서는 카메라가 열린다. 여기서는 예시 사진을 찍은 것으로 한다.
  page.on('filechooser', (chooser) => void chooser.setFiles(PHOTO));
  await page.goto(BASE);
  return page;
}

async function still(page: Page, name: string) {
  await page.waitForTimeout(1500);
  await page.screenshot({ path: join(OUT, name) });
}

const shutter = (page: Page) => page.getByRole('button', { name: '광고 찍기' });
const picked = (page: Page) => page.getByRole('heading', { name: /골랐습니다/ }).waitFor();
const confirm = (page: Page) => page.getByRole('button', { name: '제품 확인하기' });
const product = (page: Page) => page.getByRole('radio', { name: /대xx약/ });
const start = (page: Page) => page.getByRole('button', { name: '고른 제품으로 검토' });
const done = (page: Page) => page.getByRole('heading', { name: '광고 원문' }).waitFor({ timeout: 120_000 });
const mark = (page: Page, order: number) => page.locator(`[data-mark="${order}"]`);

if (what === 'stills') {
  for (const [kind, options] of [
    ['phone', PHONE],
    ['desk', DESK],
  ] as const) {
    const page = await open(options);
    if (kind === 'phone') await still(page, 'phone-camera.png');
    await shutter(page).click();
    await picked(page);
    if (kind === 'phone') await still(page, 'phone-phrases.png');
    await confirm(page).click();
    await product(page).check();
    await start(page).click();
    await done(page);
    if (kind === 'phone') {
      await page.evaluate(() => scrollTo(0, 150));
      await still(page, 'phone-result.png');
    }
    await mark(page, 1).click();
    await still(page, kind === 'phone' ? 'phone-evidence.png' : 'workbench.png');
    if (kind === 'desk') {
      const trace = page.locator('details').last();
      await trace.locator('summary').click();
      await trace.screenshot({ path: join(OUT, 'trace.png') });
      console.log(await trace.innerText());
    }
  }
} else if (what === 'film') {
  const desk = await open(DESK);
  await desk.getByRole('button', { name: '이름이 같은 제품 고르기' }).click();
  await desk.waitForURL(/\/reviews\//);
  await still(desk, 'candidates.png');

  const phone = await open(PHONE);
  const stop = await record(phone);
  await phone.waitForTimeout(1900);
  await tap(phone, shutter(phone), 0);
  await picked(phone);
  await phone.waitForTimeout(1900);
  await tap(phone, confirm(phone), 1300);
  await tap(phone, product(phone), 700);
  await tap(phone, start(phone), 0);
  await done(phone);
  await phone.waitForTimeout(1600);
  await scroll(phone, 190);
  await phone.waitForTimeout(900);
  for (const order of [2, 1]) {
    await tap(phone, mark(phone, order), 2300);
    if (order === 2) await tap(phone, phone.getByRole('button', { name: '닫기' }), 600);
  }
  stop(join(OUT, 'demo.gif'));
} else {
  throw new Error('stills 나 film 을 적는다');
}
await browser.close();

/** 어디를 눌렀는지 보이게 점을 하나 그렸다가 지운다. */
async function tap(page: Page, target: Locator, rest: number) {
  await target.scrollIntoViewIfNeeded();
  const box = await target.boundingBox();
  if (!box) throw new Error('화면에 없는 것을 누르려 했다');
  const [x, y] = [box.x + Math.min(box.width / 2, 170), box.y + box.height / 2];
  await page.evaluate(
    ([left, top]) => {
      const dot = document.createElement('div');
      dot.style.cssText =
        `position:fixed;z-index:9999;left:${left - 22}px;top:${top - 22}px;width:44px;height:44px;border-radius:50%;` +
        'pointer-events:none;background:rgba(255,255,255,.55);border:2px solid rgba(12,20,17,.55)';
      document.body.append(dot);
      dot.animate(
        [
          { scale: 0.5, opacity: 0 },
          { scale: 1, opacity: 1, offset: 0.4 },
          { scale: 1.25, opacity: 0 },
        ],
        620,
      );
      setTimeout(() => dot.remove(), 600);
    },
    [x, y],
  );
  await page.waitForTimeout(300);
  await target.click();
  await page.waitForTimeout(rest);
}

async function scroll(page: Page, to: number) {
  await page.evaluate((top) => scrollTo({ top, behavior: 'smooth' }), to);
  await page.waitForTimeout(700);
}

/** 화면이 바뀔 때마다 오는 장면을 모아 두었다가 걸린 시간 그대로 GIF 로 잇는다. */
async function record(page: Page) {
  const dir = mkdtempSync(join(tmpdir(), 'capture-'));
  const frames: { file: string; at: number }[] = [];
  const cdp = await page.context().newCDPSession(page);
  cdp.on('Page.screencastFrame', ({ data, sessionId, metadata }) => {
    const file = join(dir, `${String(frames.length).padStart(5, '0')}.jpg`);
    writeFileSync(file, Buffer.from(data, 'base64'));
    frames.push({ file, at: metadata.timestamp ?? Date.now() / 1000 });
    void cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => undefined);
  });
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 780, maxHeight: 1560 });
  return (target: string) => {
    const lines = frames.map(({ file, at }, i) => {
      const seconds = i + 1 < frames.length ? frames[i + 1].at - at : 1.5;
      return `file '${file.replaceAll('\\', '/')}'\nduration ${seconds.toFixed(3)}`;
    });
    // concat 은 마지막 장면의 길이를 버린다. 한 번 더 적어야 남는다.
    lines.push(`file '${frames.at(-1)!.file.replaceAll('\\', '/')}'`);
    writeFileSync(join(dir, 'list.txt'), lines.join('\n'));
    const colors =
      'split[a][b];[a]palettegen=max_colors=128:stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle';
    const args = ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', join(dir, 'list.txt')];
    const made = spawnSync('ffmpeg', [...args, '-vf', `fps=8,scale=420:-2:flags=lanczos,${colors}`, target]);
    if (made.status !== 0) throw new Error(`ffmpeg: ${made.error ?? made.stderr}`);
    rmSync(dir, { recursive: true });
  };
}
