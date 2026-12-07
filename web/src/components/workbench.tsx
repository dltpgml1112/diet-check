'use client';

import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { VERDICT_SHORT } from '@/lib/review/labels';
import type { AdPhotos } from '@/lib/review/photo';
import type { Decision, Meta, Method, Product, Review, Run, Verdict } from '@/lib/review/types';
import { AdPhoto } from './ad-photo';
import { AdText } from './ad-text';
import { AgentTrace } from './agent-trace';
import { DecisionForm } from './decision-form';
import { EvidencePane } from './evidence-pane';
import { Icon, VerdictIcon } from './icons';
import { ClaimActions, ClaimVerdict } from './claim-verdict';
import { Thread } from './thread';
import styles from './workbench.module.css';

const WIDE = '(min-width: 1024px)';

interface Props {
  review: Review;
  photos: AdPhotos | null;
  product: Product;
  run: Run;
  finished: Run[];
  meta: Meta;
  onMethod: (method: Method) => void;
  onDecision: (claimId: number, decision: Decision) => void;
}

/**
 * 원문, 판정, 근거를 나란히 놓는 작업대.
 * 문구를 고르면 걸린 구절과 근거 구절이 선으로 이어진다. 좁은 화면에서는 같은 내용이 아래에서 올라온다.
 */
export function Workbench({ review, photos, product, run, finished, meta, onMethod, onDecision }: Props) {
  const bench = useRef<HTMLDivElement>(null);
  const wide = useWide();
  const [picked, setPicked] = useState<number | null>(null);
  const [asText, setAsText] = useState(false);
  const onPhoto = photos !== null && !asText;

  const first = run.claims.find((c) => c.verdict === 'OVERREACH') ?? run.claims[0];
  const active = picked ?? (wide ? first?.order : null);
  const index = run.claims.findIndex((c) => c.order === active);
  const claim = index >= 0 ? run.claims[index] : undefined;

  // 좁은 화면에서는 아래에서 올라온 판정에 가리지 않게 고른 문구를 위로 올린다.
  useEffect(() => {
    if (wide || picked === null) return;
    placeOf(bench.current, picked)?.scrollIntoView({ block: 'start' });
  }, [wide, picked]);

  function close() {
    placeOf(bench.current, active)?.focus({ preventScroll: true });
    setPicked(null);
  }

  const count = (verdict: Verdict) => run.claims.filter((c) => c.verdict === verdict).length;

  return (
    <div ref={bench} className={styles.bench} data-open={claim !== undefined}>
      <header className={styles.head}>
        <div>
          <h1>{product.name}</h1>
          <p>
            {product.company}, 신고번호 <span className="num">{product.report_no}</span>
          </p>
        </div>
        <fieldset className={styles.methods}>
          <legend>검토 방식</legend>
          {meta.methods.map((m) => (
            <button key={m.id} type="button" aria-pressed={m.id === run.method} onClick={() => onMethod(m.id)}>
              {m.label}
              {!finished.some((r) => r.method === m.id) && <span className="sr-only"> (아직 돌리지 않음)</span>}
            </button>
          ))}
        </fieldset>
      </header>

      {run.provider === 'sample' && (
        <p className={styles.sample}>
          샘플 모드 결과입니다. 공개본은 미리 돌려 저장해 둔 결과를 다시 보여 주며, 판정 품질은 실제 모델과 다릅니다.
        </p>
      )}

      <div className={styles.columns}>
        <section className={styles.ad} data-photo={onPhoto} aria-labelledby="ad-title">
          <div className={styles.adHead}>
            <h2 id="ad-title">광고 원문</h2>
            <ul className={`${styles.counts} num`}>
              {(['OVERREACH', 'ALIGNED', 'HOLD'] as const).map((v) => (
                <li key={v} data-verdict={v}>
                  <VerdictIcon verdict={v} size={13} /> {VERDICT_SHORT[v]} {count(v)}
                </li>
              ))}
            </ul>
          </div>
          {onPhoto ? (
            <AdPhoto adText={review.ad_text} photos={photos} claims={run.claims} active={active} onPick={setPicked} />
          ) : (
            <AdText text={review.ad_text} claims={run.claims} active={active} onPick={setPicked} />
          )}
          <p className={styles.hint}>
            문구를 누르면 판정과 근거가 열립니다.
            {photos && (
              <button type="button" onClick={() => setAsText((now) => !now)}>
                {asText ? '사진으로 보기' : '글로 보기'}
              </button>
            )}
          </p>
        </section>

        {claim && (
          <div
            className={styles.detail}
            data-picked={picked !== null}
            role="region"
            aria-label={`문구 ${claim.order} 검토 결과`}
            key={claim.id}
          >
            <div className={styles.move}>
              <span className="num">
                문구 {index + 1} / {run.claims.length}
              </span>
              <button type="button" disabled={index === 0} onClick={() => setPicked(run.claims[index - 1].order)}>
                <Icon name="prev" />
                <span className="sr-only">이전 문구</span>
              </button>
              <button
                type="button"
                disabled={index === run.claims.length - 1}
                onClick={() => setPicked(run.claims[index + 1].order)}
              >
                <Icon name="next" />
                <span className="sr-only">다음 문구</span>
              </button>
              <button type="button" className={styles.close} onClick={close}>
                <Icon name="close" />
                <span className="sr-only">닫기</span>
              </button>
            </div>
            <div className={styles.verdict}>
              <ClaimVerdict claim={claim} finished={finished} current={run.method} />
            </div>
            <div className={styles.evidence}>
              <EvidencePane claim={claim} product={product} />
            </div>
            <div className={styles.actions}>
              <ClaimActions claim={claim} />
              <DecisionForm claim={claim} onSaved={(decision) => onDecision(claim.id, decision)} />
            </div>
          </div>
        )}
      </div>

      {wide && claim && <Thread bench={bench} token={claim.id} verdict={claim.verdict} />}
      <AgentTrace run={run} />
    </div>
  );
}

/** 사진에 있으면 사진 위의 자리, 없으면 글에서의 자리. */
function placeOf(root: HTMLElement | null, order: number | null | undefined): HTMLElement | null {
  return root?.querySelector<HTMLElement>(`[data-mark="${order}"], [data-claim="${order}"]`) ?? null;
}

function useWide(): boolean {
  return useSyncExternalStore(
    (changed) => {
      const media = matchMedia(WIDE);
      media.addEventListener('change', changed);
      return () => media.removeEventListener('change', changed);
    },
    () => matchMedia(WIDE).matches,
    () => true,
  );
}
