import styles from './stepper.module.css';

const STEPS = ['입력', '제품 확인', '문구 검토', '근거와 판정'] as const;
const AT = { product: 1, review: 2, done: 3 } as const;

export function Stepper({ stage }: { stage: keyof typeof AT }) {
  return (
    <ol className={styles.steps} aria-label="진행 단계">
      {STEPS.map((label, i) => (
        <li
          key={label}
          data-state={i < AT[stage] ? 'done' : i === AT[stage] ? 'now' : 'next'}
          aria-current={i === AT[stage] ? 'step' : undefined}
        >
          {label}
        </li>
      ))}
    </ol>
  );
}
