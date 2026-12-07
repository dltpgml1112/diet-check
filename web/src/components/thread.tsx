'use client';

import { useEffect, useState, type RefObject } from 'react';
import type { Verdict } from '@/lib/review/types';
import styles from './thread.module.css';

interface Props {
  bench: RefObject<HTMLDivElement | null>;
  token: number;
  verdict: Verdict;
}

/**
 * 걸린 구절, 판정, 근거 구절을 잇는 선.
 * `data-thread` 가 붙은 세 자리를 재서 그린다. 스크롤과 크기 변화에는 다시 재기만 하고 새로 긋지 않는다.
 */
export function Thread({ bench, token, verdict }: Props) {
  const [lines, setLines] = useState<string[]>([]);

  useEffect(() => {
    const root = bench.current;
    if (!root) return;
    const measure = () => setLines(draw(root));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(root);
    addEventListener('scroll', measure, { passive: true });
    void document.fonts.ready.then(measure);
    return () => {
      observer.disconnect();
      removeEventListener('scroll', measure);
    };
  }, [bench, token]);

  return (
    <svg className={styles.thread} data-thread-lines="" data-verdict={verdict} aria-hidden="true" key={token}>
      {lines.map((d, i) => (
        <path key={i} d={d} pathLength={1} />
      ))}
    </svg>
  );
}

function draw(root: HTMLElement): string[] {
  const base = root.getBoundingClientRect();
  const find = (name: string) => root.querySelector(`[data-thread="${name}"]`);
  const from = [...(find('from')?.getClientRects() ?? [])].at(-1);
  const via = find('via')?.getBoundingClientRect();
  const to = find('to')?.getClientRects()[0];
  if (!from || !via) return [];
  const x = (value: number) => Math.round(value - base.left);
  const y = (value: number) => Math.round(value - base.top);
  const middle = y(via.top) + 30;
  const lines = [curve(x(from.right), y(from.bottom) - 1, x(via.left), middle)];
  if (to) lines.push(curve(x(via.right), middle, x(to.left), y(to.top + to.height / 2)));
  return lines;
}

/** 구절 밑줄에서 곧게 나가 마지막 여백에서 굽는다. 가까운 글자를 가로지르지 않게 한다. */
function curve(x1: number, y1: number, x2: number, y2: number): string {
  const bend = Math.max(x1, x2 - 64);
  const half = (x2 - bend) / 2;
  return `M${x1} ${y1} H${bend} C${bend + half} ${y1}, ${x2 - half} ${y2}, ${x2} ${y2}`;
}
