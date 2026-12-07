import { STEP_LABEL } from '@/lib/review/labels';
import type { Run } from '@/lib/review/types';
import styles from './agent-trace.module.css';

/** 판정이 나온 과정. 역할별로 무엇을 받아 무엇을 냈는지 저장된 기록을 그대로 보인다. */
export function AgentTrace({ run }: { run: Run }) {
  return (
    <details className={styles.trace}>
      <summary>
        검토 과정
        <span className="num">
          {run.method_label}
          {run.model && `, ${run.model}`}, {run.steps.length}단계, {run.latency_ms.toLocaleString('ko-KR')}ms
          {run.input_tokens > 0 &&
            `, 입력 ${run.input_tokens.toLocaleString('ko-KR')} / 출력 ${run.output_tokens.toLocaleString('ko-KR')} 토큰`}
        </span>
      </summary>
      <ol>
        {run.steps.map((step, i) => (
          <li key={i}>
            <h3>
              {STEP_LABEL[step.role].title}
              {step.attempt > 1 && ` (${step.attempt}번째)`}
              <span className="num">{step.latency_ms.toLocaleString('ko-KR')}ms</span>
            </h3>
            <p>{step.failure_reason || STEP_LABEL[step.role].doing}</p>
            <div>
              <Data title="입력" value={step.input} />
              <Data title="출력" value={step.output} />
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Data({ title, value }: { title: string; value: unknown }) {
  return (
    <figure>
      <figcaption>{title}</figcaption>
      <pre tabIndex={0}>{readable(value)}</pre>
    </figure>
  );
}

/** 문구 번호마다 한 줄. 들여쓴 JSON 은 숫자 하나가 한 줄을 차지해 읽기 어렵다. */
function readable(value: unknown): string {
  if (typeof value !== 'object' || value === null) return JSON.stringify(value);
  return Object.entries(value)
    .map(([key, item]) =>
      typeof item === 'object' && item !== null && !Array.isArray(item)
        ? [`${key}:`, ...Object.entries(item).map(([k, v]) => `  ${k}: ${JSON.stringify(v)}`)].join('\n')
        : `${key}: ${JSON.stringify(item)}`,
    )
    .join('\n');
}
