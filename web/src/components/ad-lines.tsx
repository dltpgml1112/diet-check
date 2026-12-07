import { Icon } from './icons';
import styles from './ad-lines.module.css';

/** 아직 판정하지 않은 광고 문구 목록. */
export function AdLines({ title, lines, held = false }: { title: string; lines: string[]; held?: boolean }) {
  return (
    <section className={styles.box}>
      <h2>{title}</h2>
      <ul>
        {lines.map((line, i) => (
          <li key={i}>
            {held && <Icon name="HOLD" />} {line}
          </li>
        ))}
      </ul>
    </section>
  );
}

export const linesOf = (text: string) => text.split('\n').filter((line) => line.trim());
