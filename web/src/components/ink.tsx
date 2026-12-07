import type { CSSProperties } from 'react';
import type { Quad } from '@/lib/review/photo';
import type { Verdict } from '@/lib/review/types';
import styles from './ink.module.css';

export type InkTone = Verdict | 'PICKED' | 'PLAIN';

export interface InkMark {
  key: string | number;
  tone: InkTone;
  quads: Quad[];
  /** 문구 안에서 걸린 구절의 자리. 더 진하게 칠한다. */
  strong?: Quad[];
  active?: boolean;
}

/** 사진 위에 형광펜으로 그은 자리. 기울어진 사진에서도 글자를 따라간다. */
export function Ink({ marks, dim = false }: { marks: InkMark[]; dim?: boolean }) {
  return (
    <svg className={styles.ink} viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true" data-dim={dim}>
      {marks.map((mark, i) => (
        <g key={mark.key} data-tone={mark.tone} data-active={mark.active} style={{ '--order': i } as CSSProperties}>
          {mark.quads.map((quad, j) => (
            <polygon key={j} className={styles.wash} points={pointsOf(quad)} />
          ))}
          {mark.strong?.map((quad, j) => (
            <polygon key={j} className={styles.strong} points={pointsOf(quad)} />
          ))}
          {mark.quads.map((quad, j) => (
            <polyline key={j} className={styles.line} points={pointsOf([quad[3], quad[2]])} />
          ))}
        </g>
      ))}
    </svg>
  );
}

const pointsOf = (points: Quad) => points.map(([x, y]) => `${x},${y}`).join(' ');
