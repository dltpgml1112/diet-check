'use client';

import { useState } from 'react';
import { HOLD_NEXT, ISSUE_LABEL, VERDICT_LABEL, VERDICT_SHORT } from '@/lib/review/labels';
import type { Claim, Method, Run } from '@/lib/review/types';
import { Icon, VerdictIcon } from './icons';
import styles from './claim-verdict.module.css';

/** 규칙과 샘플 모드의 설명은 코드가 쓴다. */
const WRITTEN_BY_CODE = ['code', 'sample'];

export function ClaimVerdict({ claim, finished, current }: { claim: Claim; finished: Run[]; current: Method }) {
  const others = finished.filter((run) => run.method !== current);
  const provider = finished.find((run) => run.method === current)?.provider ?? 'code';
  return (
    <div className={styles.card} data-verdict={claim.verdict} data-thread="via">
      <p className={styles.quote}>{claim.text}</p>
      <p className={styles.badge}>
        <VerdictIcon verdict={claim.verdict} /> {VERDICT_LABEL[claim.verdict]}
        {claim.verdict === 'HOLD' && claim.hold_label && <span>{claim.hold_label}</span>}
      </p>
      {claim.issues.length > 0 && (
        <ul className={styles.issues}>
          {claim.issues.map((issue) => (
            <li key={issue}>{ISSUE_LABEL[issue]}</li>
          ))}
        </ul>
      )}
      <p className={styles.reason}>{claim.rationale || HOLD_NEXT[claim.hold_reason]}</p>
      {claim.verdict === 'HOLD' && claim.rationale && HOLD_NEXT[claim.hold_reason] && (
        <p className={styles.next}>{HOLD_NEXT[claim.hold_reason]}</p>
      )}
      {!WRITTEN_BY_CODE.includes(provider) && (
        <p className={styles.note}>설명은 모델이 썼습니다. 원문과 대조한 것은 인용 문단입니다.</p>
      )}
      {others.length > 0 && (
        <p className={styles.others}>
          {others.map((run) => {
            const same = run.claims.find((c) => c.order === claim.order);
            return (
              <span key={run.id}>
                {run.method_label} <b>{same ? VERDICT_SHORT[same.verdict] : '없음'}</b>
              </span>
            );
          })}
        </p>
      )}
    </div>
  );
}

export function ClaimActions({ claim }: { claim: Claim }) {
  const [copied, setCopied] = useState(false);
  if (!claim.suggestion) return null;
  return (
    <section className={styles.suggestion}>
      <h3>수정 제안</h3>
      <p className={styles.before}>{claim.text}</p>
      <p className={styles.after}>{claim.suggestion}</p>
      <button
        type="button"
        className="btn small"
        onClick={() => {
          void navigator.clipboard?.writeText(claim.suggestion).then(() => setCopied(true));
        }}
      >
        <Icon name={copied ? 'ALIGNED' : 'copy'} /> {copied ? '복사했습니다' : '제안 문구 복사'}
      </button>
    </section>
  );
}
