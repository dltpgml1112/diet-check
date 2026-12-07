/**
 * 글자 인식 평가에 쓸 광고 그림을 만든다. 문구는 정답셋(evaluation/gold/claims.json)의 지어낸 문구다.
 * 배치 세 가지를 제품마다 돌아가며 쓴다. 찍은 것처럼 기울이고 흐리는 일은 서버 쪽 명령이 한다.
 *
 *   npx tsx tools/eval-posters.mts <그림을 둘 폴더>
 */
import { mkdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from '@playwright/test';

interface Case {
  id: string;
  product_query: string;
  claims: { text: string }[];
}

const out = process.argv[2];
if (!out) throw new Error('그림을 둘 폴더를 적는다');
mkdirSync(out, { recursive: true });
const root = join(process.cwd(), '..');
const gold = JSON.parse(readFileSync(join(root, 'evaluation/gold/claims.json'), 'utf8')) as { cases: Case[] };
const font = pathToFileURL(join(process.cwd(), 'src/fonts/WantedSansVariable.woff2')).href;

const STYLES = [
  // 왼쪽 큰 제목과 아래 목록
  `body{background:#ffd12e;color:#1d1a12} .name{align-self:start;padding:10px 26px;border-radius:99px;background:#1d1a12;color:#ffd12e}
   .head{font-size:88px;font-weight:900} ul{margin:auto -64px -64px;padding:34px 64px;background:#fff} li{padding:13px 0;border-bottom:3px solid #eee6cf;font-size:40px;font-weight:700}`,
  // 어두운 바탕에 가운데 맞춘 흰 글자
  `body{background:#123a34;color:#fff;text-align:center} .name{color:#f5c96b} .head{font-size:80px;font-weight:800} ul{margin:auto 0} li{margin:26px 0;font-size:42px;font-weight:600}`,
  // 상세 페이지처럼 칸을 나눈 것
  `body{background:#f4ece6;color:#3a2320} .name{font-size:52px;font-weight:800} .head{padding:34px;border-radius:26px;background:#c9374a;color:#fff;font-size:66px;font-weight:800}
   ul{display:grid;gap:18px} li{padding:22px 28px;border-radius:18px;background:#fff;font-size:38px;font-weight:650}`,
];

const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL ?? 'chrome' });
const page = await browser.newPage({ viewport: { width: 1000, height: 1400 } });
await page.goto(pathToFileURL(join(process.cwd(), 'tools/sample-ad/poster.html')).href);
for (const [i, { id, product_query, claims }] of gold.cases.entries()) {
  const [head, ...rest] = claims.map((c) => c.text.replace(/&/g, '&amp;').replace(/</g, '&lt;'));
  await page.setContent(
    `<html lang="ko"><style>
      @font-face{font-family:Wanted;src:url('${font}') format('woff2');font-weight:400 1000}
      *{box-sizing:border-box;margin:0} body{display:flex;flex-direction:column;gap:40px;width:1000px;height:1400px;padding:64px;
      font-family:Wanted;letter-spacing:-.025em;word-break:keep-all;line-height:1.25} .name{font-size:44px;font-weight:800} ul{padding:0;list-style:none}
      ${STYLES[i % STYLES.length]}</style>
      <p class="name">${product_query}</p><p class="head">${head}</p><ul>${rest.map((t) => `<li>${t}</li>`).join('')}</ul></html>`,
  );
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: join(out, `${id}.png`) });
}
await browser.close();
console.log(`${gold.cases.length}장`);
