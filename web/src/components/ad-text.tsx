'use client';

import type { KeyboardEvent, ReactNode } from 'react';
import { VERDICT_LABEL } from '@/lib/review/labels';
import type { Claim } from '@/lib/review/types';
import { VerdictIcon } from './icons';
import styles from './ad-text.module.css';

interface Props {
  text: string;
  claims: Claim[];
  active: number | null | undefined;
  onPick: (order: number) => void;
}

/** 담당자가 넣은 광고 글을 그대로 보이고 문구 자리만 누를 수 있게 한다. */
export function AdText({ text, claims, active, onPick }: Props) {
  const parts: ReactNode[] = [];
  let at = 0;
  for (const claim of claims) {
    if (claim.start > at) parts.push(text.slice(at, claim.start));
    const opensLine = claim.start === 0 || text[claim.start - 1] === '\n';
    parts.push(
      <ClaimSpan key={claim.id} claim={claim} opensLine={opensLine} active={claim.order === active} onPick={onPick} />,
    );
    at = claim.end;
  }
  if (at < text.length) parts.push(text.slice(at));

  function move(event: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    const all = [...event.currentTarget.querySelectorAll<HTMLElement>('[data-claim]')];
    const next = all[all.indexOf(document.activeElement as HTMLElement) + step];
    if (!next) return;
    event.preventDefault();
    next.focus();
    onPick(Number(next.dataset.claim));
  }

  return (
    <div className={styles.text} onKeyDown={move}>
      {parts}
    </div>
  );
}

interface SpanProps {
  claim: Claim;
  opensLine: boolean;
  active: boolean;
  onPick: (order: number) => void;
}

function ClaimSpan({ claim, opensLine, active, onPick }: SpanProps) {
  const at = claim.phrase ? claim.text.indexOf(claim.phrase) : -1;
  return (
    <span
      role="button"
      tabIndex={0}
      className={styles.claim}
      data-claim={claim.order}
      data-opens-line={opensLine}
      data-verdict={claim.verdict}
      aria-pressed={active}
      onClick={() => onPick(claim.order)}
      onKeyDown={(event) => {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        onPick(claim.order);
      }}
    >
      <span className={styles.icon}>
        <VerdictIcon verdict={claim.verdict} size={12} />
        <span className="sr-only">{VERDICT_LABEL[claim.verdict]}: </span>
      </span>
      {at < 0 ? (
        <span className={styles.phrase} data-thread={active ? 'from' : undefined}>
          {claim.text}
        </span>
      ) : (
        <>
          {claim.text.slice(0, at)}
          <mark className={styles.phrase} data-thread={active ? 'from' : undefined}>
            {claim.phrase}
          </mark>
          {claim.text.slice(at + claim.phrase.length)}
        </>
      )}
    </span>
  );
}
