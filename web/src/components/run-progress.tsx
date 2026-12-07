import { STEP_LABEL } from '@/lib/review/labels';
import type { Method, Product, Step } from '@/lib/review/types';
import type { AdPhotos } from '@/lib/review/photo';
import { AdLines, linesOf } from './ad-lines';
import { AdPhoto } from './ad-photo';
import { Icon } from './icons';
import styles from './run-progress.module.css';

const PLAN: Record<Method, Step['role'][]> = {
  rules: ['judge', 'verify'],
  single: ['retrieve', 'judge', 'verify'],
  multi: ['research', 'retrieve', 'judge', 'verify'],
};

interface Props {
  product: Product;
  adText: string;
  photos: AdPhotos | null;
  method: Method;
  methodLabel: string;
  steps: Step[];
  waiting: boolean;
  failure?: string;
  onRetry: () => void;
}

/** 서버가 끝낸 단계만 표시한다. 시간을 맞춘 가짜 진행은 없다. */
export function RunProgress(props: Props) {
  const { product, adText, photos, method, methodLabel, steps, waiting, failure, onRetry } = props;
  const next = waiting ? (PLAN[method].find((role) => !steps.some((s) => s.role === role)) ?? 'verify') : null;
  return (
    <div className={`${styles.box} rise`}>
      <section aria-live="polite" aria-busy={waiting}>
        <h1>{waiting ? `${product.name} 문구를 검토하고 있습니다` : '검토를 끝내지 못했습니다'}</h1>
        <p className={styles.method}>{methodLabel} 방식</p>
        <ol>
          {steps.map((step, i) => (
            <li key={i} data-state={step.status === 'OK' ? 'ok' : 'failed'}>
              <Icon name={step.status === 'OK' ? 'ALIGNED' : 'close'} />
              <b>
                {STEP_LABEL[step.role].title}
                {step.attempt > 1 && ` (${step.attempt}번째)`}
              </b>
              <span className="num">{step.failure_reason || `${step.latency_ms.toLocaleString('ko-KR')}ms`}</span>
            </li>
          ))}
          {next && (
            <li data-state="now">
              <i />
              <b>{STEP_LABEL[next].title}</b>
              <span>{STEP_LABEL[next].doing}</span>
            </li>
          )}
        </ol>
        {failure && (
          <div className={styles.failure} role="alert">
            <p>{failure}</p>
            <button className="btn primary" onClick={onRetry}>
              다시 시도
            </button>
          </div>
        )}
      </section>
      {photos ? (
        <AdPhoto adText={adText} photos={photos} scanning={waiting} />
      ) : (
        <AdLines title="광고 문구" lines={linesOf(adText)} />
      )}
    </div>
  );
}
