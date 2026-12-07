'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { confirmProduct, getReview, messageOf, runReview } from '@/lib/review/client';
import type { Meta, Method, Review, Run, Step } from '@/lib/review/types';
import { useAdPhotos } from './ad-photo';
import { Icon } from './icons';
import { ProductCandidates, ProductCard, ProductMissing } from './product-confirm';
import { RunProgress } from './run-progress';
import { Stepper } from './stepper';
import { Workbench } from './workbench';
import styles from './review-screen.module.css';

/** 한 검수의 모든 상태. 서버가 준 `status` 로만 화면을 가르고 따로 상태를 지어내지 않는다. */
export function ReviewScreen({ initial, meta }: { initial: Review; meta: Meta }) {
  const [review, setReview] = useState(initial);
  const [live, setLive] = useState<{ method: Method; steps: Step[] } | null>(null);
  const [failed, setFailed] = useState<{ message: string; method: Method } | null>(null);
  const [shown, setShown] = useState<Method | null>(null);
  const photos = useAdPhotos(review.id);

  const finished = review.runs.filter((run) => run.status === 'DONE');
  const current: Run | undefined = finished.find((run) => run.method === shown) ?? finished.at(-1);
  const elsewhere = review.status === 'RUNNING' && !live;

  // 다른 창에서 돌리고 있거나 도중에 새로 고친 경우. 끝날 때까지 결과를 다시 묻는다.
  useEffect(() => {
    if (!elsewhere) return;
    const timer = setInterval(() => {
      getReview(review.id).then(setReview, () => undefined);
    }, 2000);
    return () => clearInterval(timer);
  }, [elsewhere, review.id]);

  async function run(method: Method) {
    setFailed(null);
    setLive({ method, steps: [] });
    try {
      const last = await runReview(review.id, method, (step) =>
        setLive((now) => (now ? { ...now, steps: [...now.steps, step] } : now)),
      );
      setReview(last.review);
      if (last.error) setFailed({ message: last.error.message, method });
      else setShown(method);
    } catch (e) {
      setFailed({ message: messageOf(e), method });
    } finally {
      setLive(null);
    }
  }

  async function choose(reportNo: string) {
    setFailed(null);
    try {
      setReview(await confirmProduct(review.id, reportNo));
    } catch (e) {
      setFailed({ message: messageOf(e), method: meta.default_method });
      return;
    }
    await run(meta.default_method);
  }

  const labelOf = (method: Method) => meta.methods.find((m) => m.id === method)?.label ?? method;
  const stage =
    review.status === 'NEEDS_PRODUCT' || (review.status === 'READY' && !live) ? 'product' : current ? 'done' : 'review';

  // 단계가 넘어가면 화면이 통째로 바뀐다. 폰에서 아래를 보던 자리에 남지 않게 한다.
  const before = useRef(stage);
  useEffect(() => {
    if (before.current !== stage) scrollTo(0, 0);
    before.current = stage;
  }, [stage]);

  return (
    <main className={`page ${styles.main}`}>
      <Stepper stage={stage} />

      {review.status === 'NEEDS_PRODUCT' &&
        (review.candidates.length > 0 ? (
          <ProductCandidates review={review} onChoose={choose} error={failed?.message} />
        ) : (
          <ProductMissing review={review} photos={photos} />
        ))}

      {review.product && review.status === 'READY' && !live && (
        <ProductCard
          product={review.product}
          note={review.match_note}
          adText={review.ad_text}
          photos={photos}
          methodLabel={labelOf(meta.default_method)}
          onStart={() => run(meta.default_method)}
        />
      )}

      {review.product && (live || elsewhere || (failed && !current)) && (
        <RunProgress
          product={review.product}
          adText={review.ad_text}
          photos={photos}
          method={live?.method ?? failed?.method ?? meta.default_method}
          methodLabel={labelOf(live?.method ?? failed?.method ?? meta.default_method)}
          steps={live?.steps ?? []}
          waiting={Boolean(live || elsewhere)}
          failure={failed?.message}
          onRetry={() => run(failed?.method ?? meta.default_method)}
        />
      )}

      {review.product && review.status === 'FAILED' && !failed && !live && !current && (
        <div className={`notice error ${styles.failed}`} role="alert">
          <span>지난 검토가 끝나지 못했습니다.</span>
          <button className="btn small" onClick={() => run(meta.default_method)}>
            다시 검토하기
          </button>
        </div>
      )}

      {current && review.product && !live && (
        <>
          {failed && (
            <div className={`notice error ${styles.failed}`} role="alert">
              <span>
                {labelOf(failed.method)} 방식: {failed.message}
              </span>
              <button className="btn small" onClick={() => run(failed.method)}>
                다시 시도
              </button>
            </div>
          )}
          <Workbench
            key={current.id}
            review={review}
            photos={photos}
            product={review.product}
            run={current}
            finished={finished}
            meta={meta}
            onMethod={(method) => (finished.some((r) => r.method === method) ? setShown(method) : run(method))}
            onDecision={(claimId, decision) =>
              setReview((now) => ({
                ...now,
                runs: now.runs.map((r) => ({
                  ...r,
                  claims: r.claims.map((c) =>
                    c.id === claimId && !c.decisions.some((d) => d.id === decision.id)
                      ? { ...c, decisions: [...c.decisions, decision] }
                      : c,
                  ),
                })),
              }))
            }
          />
          <p className={styles.saved}>
            <Link className="btn primary" href="/">
              <Icon name="camera" /> 다른 광고 찍기
            </Link>
            <span>
              이 검수는 저장됐습니다. <Link href="/history">검토 이력에서 다시 열기</Link>
            </span>
          </p>
        </>
      )}
    </main>
  );
}
