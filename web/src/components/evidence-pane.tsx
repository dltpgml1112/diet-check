import { dateText } from '@/lib/review/labels';
import type { Citation, Claim, Product } from '@/lib/review/types';
import { Icon } from './icons';
import styles from './evidence-pane.module.css';

/** 판정에 쓴 문단 전체와 그 안의 인용 구절. 인용 자리는 서버가 원문에서 확인한 위치다. */
export function EvidencePane({ claim, product }: { claim: Claim; product: Product }) {
  const own = claim.citations.filter((c) => c.section !== 'REGULATION');
  const standards = claim.citations.filter((c) => c.section === 'REGULATION');
  return (
    <div className={styles.pane}>
      <h2>{own.length ? '연결된 근거' : '연결된 근거 없음'}</h2>
      {own.length ? (
        own.map((citation, i) => <Passage key={citation.id} citation={citation} first={i === 0} />)
      ) : (
        <div className={styles.empty}>
          <p>이 문구와 맞댈 신고 원문이 없습니다. 이 제품이 신고한 인정 기능성은 아래와 같습니다.</p>
          <blockquote>{product.primary_function || '인정 기능성 항목이 비어 있습니다.'}</blockquote>
          <Source name="식약처 품목제조신고" url={product.source_url} />
        </div>
      )}
      {standards.length > 0 && (
        <>
          <h2>함께 볼 광고 기준</h2>
          {standards.map((citation) => (
            <Passage key={citation.id} citation={citation} />
          ))}
          <p className={styles.caution}>위반 여부를 판정한 것이 아니라 담당자가 같이 읽을 조항입니다.</p>
        </>
      )}
    </div>
  );
}

function Passage({ citation, first = false }: { citation: Citation; first?: boolean }) {
  const { text, start, end } = citation;
  return (
    <article className={styles.passage} data-section={citation.section}>
      <h3>
        {citation.section_label}
        {citation.heading && <span>{citation.heading}</span>}
      </h3>
      <p>
        {text.slice(0, start)}
        <mark data-thread={first ? 'to' : undefined}>{text.slice(start, end)}</mark>
        {text.slice(end)}
      </p>
      <Source name={citation.source_name} url={citation.source_url} asOf={citation.as_of} />
    </article>
  );
}

function Source({ name, url, asOf }: { name: string; url: string; asOf?: string }) {
  return (
    <footer className={styles.source}>
      <span className="num">
        {name}
        {asOf && `, ${dateText(asOf)} 기준`}
      </span>
      <a href={url} target="_blank" rel="noreferrer">
        원문 열기 <Icon name="open" size={13} />
      </a>
    </footer>
  );
}
