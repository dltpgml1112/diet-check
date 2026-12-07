import { describe, expect, it } from 'vitest';
import { bounds, composeAd, markFor, type Quad, type ReadLine } from './photo';

const box = (left: number, top: number, right: number, bottom: number): Quad => [
  [left, top],
  [right, top],
  [right, bottom],
  [left, bottom],
];
const line = (text: string, quad: Quad): ReadLine => ({ text, quad });

const first = {
  text: '체지방 감소에 도움',
  photo: 0,
  lines: [line('체지방 감소에', box(0, 0, 0.6, 0.1)), line('도움', box(0, 0.1, 0.2, 0.2))],
};
const second = { text: '2주 만에 -5kg', photo: 1, lines: [line('2주 만에 -5kg', box(0.1, 0.5, 0.9, 0.6))] };

describe('사진 문구의 자리', () => {
  it('고른 문구를 한 줄씩 잇고 광고 글에서의 자리를 남긴다', () => {
    const ad = composeAd([
      first,
      { text: '  ', photo: 0, lines: [] },
      second,
      { text: '직접 적은 문구', photo: 0, lines: [] },
    ]);
    expect(ad.text).toBe('체지방 감소에 도움\n2주 만에 -5kg\n직접 적은 문구');
    expect(ad.placed.map((p) => ad.text.slice(p.start, p.end))).toEqual(['체지방 감소에 도움', '2주 만에 -5kg']);
  });

  it('문구 일부는 그 글자가 있는 데만 가리킨다', () => {
    const ad = composeAd([first, second]);
    const at = ad.text.indexOf('-5kg');
    const mark = markFor(ad.text, ad.placed, at, at + 4)!;
    const area = bounds(mark.quads);
    expect(mark.photo).toBe(1);
    expect(area.left).toBeGreaterThan(0.5);
    expect(area.left + area.width).toBeCloseTo(0.9);
  });

  it('줄이 바뀐 문구는 줄마다 자리가 있다', () => {
    const ad = composeAd([first, second]);
    expect(markFor(ad.text, ad.placed, 0, first.text.length)!.quads).toHaveLength(2);
    expect(markFor(ad.text, ad.placed, 0, 3)!.quads).toHaveLength(1);
    expect(markFor(ad.text, ad.placed, 0, first.text.length)!.quads).toEqual(first.lines.map((l) => l.quad));
  });

  it('글을 고쳤으면 문구 전체를, 사진에 없는 문구는 아무 데도 가리키지 않는다', () => {
    const ad = composeAd([
      { ...second, text: '2주 만에 -6kg' },
      { text: '직접 적은 문구', photo: 0, lines: [] },
    ]);
    expect(markFor(ad.text, ad.placed, 0, 2)!.quads).toEqual([second.lines[0].quad]);
    const typed = ad.text.indexOf('직접');
    expect(markFor(ad.text, ad.placed, typed, typed + 2)).toBeNull();
  });
});
