/** 사진에서 읽은 문구의 자리. 서버(`/api/v1/photos`)가 주는 좌표는 사진 크기를 1로 본 값이다. */

/** 왼쪽 위부터 시계 방향 네 점. */
export type Quad = [number, number][];

export interface ReadLine {
  text: string;
  quad: Quad;
}

export interface PhotoReading {
  product_query: string;
  company: string;
  phrases: { text: string; picked: boolean; lines: ReadLine[] }[];
  latency_ms: number;
}

export interface Shot {
  image: Blob;
  width: number;
  height: number;
}

/** 검수에 넣은 문구가 어느 사진 어느 줄에서 왔는지. `start`, `end` 는 광고 글에서의 자리다. */
export interface Placed {
  photo: number;
  start: number;
  end: number;
  lines: ReadLine[];
}

export interface AdPhotos {
  shots: Shot[];
  placed: Placed[];
}

export interface Mark {
  photo: number;
  quads: Quad[];
}

/** 고른 문구를 한 줄에 하나씩 이어 광고 글을 만들고 각 문구의 자리를 적는다. */
export function composeAd(phrases: { text: string; photo: number; lines: ReadLine[] }[]): {
  text: string;
  placed: Placed[];
} {
  let text = '';
  const placed: Placed[] = [];
  for (const phrase of phrases) {
    const clean = phrase.text.replace(/\s+/g, ' ').trim();
    if (!clean) continue;
    if (text) text += '\n';
    const start = text.length;
    text += clean;
    if (phrase.lines.length) placed.push({ photo: phrase.photo, start, end: text.length, lines: phrase.lines });
  }
  return { text, placed };
}

/** 광고 글의 한 구간이 사진에서 차지하는 자리. 사람이 글을 고쳤으면 그 문구 전체를 가리킨다. */
export function markFor(adText: string, placed: Placed[], start: number, end: number): Mark | null {
  const phrase = placed.find((p) => p.start < end && start < p.end);
  if (!phrase) return null;
  const written = adText.slice(phrase.start, phrase.end);
  const read = phrase.lines.map((line) => line.text.replace(/\s+/g, ' ').trim()).join(' ');
  const whole = { photo: phrase.photo, quads: phrase.lines.map((line) => line.quad) };
  if (written !== read) return whole;

  const quads: Quad[] = [];
  let at = phrase.start;
  for (const line of phrase.lines) {
    const text = line.text.replace(/\s+/g, ' ').trim();
    const from = Math.max(start - at, 0);
    const to = Math.min(end - at, text.length);
    if (from < to) {
      const total = inkWidth(text);
      quads.push(slice(line.quad, inkWidth(text.slice(0, from)) / total, inkWidth(text.slice(0, to)) / total));
    }
    at += text.length + 1;
  }
  return quads.length ? { photo: phrase.photo, quads } : whole;
}

/** 한글은 네모 한 칸, 숫자와 로마자는 그 절반쯤으로 보고 글자 자리를 어림한다. */
function inkWidth(text: string): number {
  let width = 0;
  for (const ch of text) width += /[ .,!'"“”‘’·:]/.test(ch) ? 0.35 : /[\x20-\x7e]/.test(ch) ? 0.58 : 1;
  return width;
}

export function slice(quad: Quad, from: number, to: number): Quad {
  const [topLeft, topRight, bottomRight, bottomLeft] = quad;
  const between = (a: [number, number], b: [number, number], t: number): [number, number] => [
    a[0] + (b[0] - a[0]) * t,
    a[1] + (b[1] - a[1]) * t,
  ];
  return [
    between(topLeft, topRight, from),
    between(topLeft, topRight, to),
    between(bottomLeft, bottomRight, to),
    between(bottomLeft, bottomRight, from),
  ];
}

export function bounds(quads: Quad[]): { left: number; top: number; width: number; height: number } {
  const xs = quads.flat().map(([x]) => x);
  const ys = quads.flat().map(([, y]) => y);
  const left = Math.min(...xs);
  const top = Math.min(...ys);
  return { left, top, width: Math.max(...xs) - left, height: Math.max(...ys) - top };
}

const MAX_EDGE = 1600;

/** 폰 사진은 크다. 글자가 읽히는 크기로 줄여 보내고, 찍은 방향대로 세운다. */
export async function shrink(file: Blob): Promise<Shot> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, MAX_EDGE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext('2d')!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const image = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.88));
  if (!image) throw new Error('사진을 줄이지 못했습니다.');
  return { image, width: canvas.width, height: canvas.height };
}
