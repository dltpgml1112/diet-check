'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useRef, useState, type FormEvent } from 'react';
import { createReview, messageOf, newKey } from '@/lib/review/client';
import { dateText } from '@/lib/review/labels';
import type { Product, Review } from '@/lib/review/types';
import type { AdPhotos } from '@/lib/review/photo';
import { savePhotos } from '@/lib/review/photo-store';
import { AdLines, linesOf } from './ad-lines';
import { AdPhoto } from './ad-photo';
import { Icon } from './icons';
import styles from './product-confirm.module.css';

/** 신고 제품이 하나로 정해졌을 때. 담당자가 맞다고 본 뒤에 검토를 시작한다. */
export function ProductCard(props: {
  product: Product;
  note: string;
  adText: string;
  photos: AdPhotos | null;
  methodLabel: string;
  onStart: () => void;
}) {
  const { product } = props;
  return (
    <div className={`${styles.confirm} rise`}>
      <section className={styles.card} aria-labelledby="product-title">
        <p className={styles.note}>
          <Icon name="ALIGNED" /> {props.note}
        </p>
        <h1 id="product-title">{product.name}</h1>
        <dl className={styles.facts}>
          <div>
            <dt>제조사</dt>
            <dd>{product.company}</dd>
          </div>
          <div>
            <dt>신고번호</dt>
            <dd className="num">{product.report_no}</dd>
          </div>
          <div>
            <dt>신고일</dt>
            <dd className="num">{dateText(product.reported_on)}</dd>
          </div>
        </dl>
        <Functions text={product.primary_function} />
        <div className={styles.actions}>
          <button className="btn primary" onClick={props.onStart}>
            이 제품으로 문구 검토
          </button>
          <Link className="btn" href="/">
            다른 제품입니다
          </Link>
          <a className="btn" href={product.source_url} target="_blank" rel="noreferrer">
            신고 원문 <Icon name="open" />
          </a>
        </div>
        <p className={styles.method}>
          {props.methodLabel} 방식으로 시작하고, 결과 화면에서 다른 방식과 비교할 수 있습니다.
        </p>
      </section>
      {props.photos ? (
        <AdPhoto adText={props.adText} photos={props.photos} />
      ) : (
        <AdLines title="이 제품과 맞댈 광고 문구" lines={linesOf(props.adText)} />
      )}
    </div>
  );
}

/** 이름이 같거나 비슷한 제품이 여럿일 때. 고르기 전에는 어떤 문구도 판정하지 않는다. */
export function ProductCandidates(props: {
  review: Review;
  onChoose: (reportNo: string) => Promise<void>;
  error?: string;
}) {
  const { review } = props;
  const [picked, setPicked] = useState('');
  const [busy, setBusy] = useState(false);

  async function confirm(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    await props.onChoose(picked);
    setBusy(false);
  }

  return (
    <form className="rise" onSubmit={confirm}>
      <h1 className={styles.title}>
        ‘{review.product_query}’ 이름과 가까운 신고 제품이 {review.candidates.length}개 있습니다
      </h1>
      <p className={styles.lead}>
        제조사와 인정 기능성이 서로 달라 검토 결과도 달라집니다. 광고 제품을 고르기 전까지 문구{' '}
        {review.held_claims.length}개는 보류합니다.
      </p>
      <fieldset className={styles.list}>
        <legend className="sr-only">신고 제품 후보</legend>
        {review.candidates.map((c) => (
          <label key={c.report_no} className={styles.candidate} data-picked={picked === c.report_no}>
            <input
              type="radio"
              name="product"
              value={c.report_no}
              checked={picked === c.report_no}
              onChange={() => setPicked(c.report_no)}
            />
            <span className={styles.who}>
              <b>{c.name}</b>
              <span>{c.company}</span>
              <span className="num">신고번호 {c.report_no}</span>
            </span>
            <Functions text={c.primary_function} compact />
          </label>
        ))}
      </fieldset>
      {props.error && (
        <p className="notice error" role="alert">
          {props.error}
        </p>
      )}
      <div className={styles.bar}>
        <button className="btn primary" disabled={!picked || busy}>
          {busy ? '확정하는 중' : '고른 제품으로 검토'}
        </button>
        <Link className="btn" href="/">
          맞는 제품이 없습니다
        </Link>
      </div>
    </form>
  );
}

/** 공식 자료에서 못 찾았을 때. 문구가 과장돼 보여도 판정하지 않고 이름을 고쳐 다시 찾게 한다. */
export function ProductMissing({ review, photos }: { review: Review; photos: AdPhotos | null }) {
  const router = useRouter();
  const [name, setName] = useState(review.product_query);
  const [company, setCompany] = useState(review.company);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const key = useRef({ content: '', value: '' });

  async function retry(event: FormEvent) {
    event.preventDefault();
    const content = `${name}\n${company}`;
    if (key.current.content !== content) key.current = { content, value: newKey() };
    setBusy(true);
    setError('');
    try {
      const next = await createReview({
        idempotency_key: key.current.value,
        product_query: name.trim(),
        company: company.trim(),
        ad_text: review.ad_text,
      });
      if (photos) await savePhotos(next.id, photos);
      router.push(`/reviews/${next.id}`);
    } catch (e) {
      setError(messageOf(e));
      setBusy(false);
    }
  }

  return (
    <section className={`${styles.missing} rise`}>
      <div>
        <h1 className={styles.title}>‘{review.product_query}’ 신고 제품을 찾지 못했습니다</h1>
        <p className={styles.lead}>
          비교할 인정 기능성이 없어 문구를 판정하지 않았습니다. 제품 뒷면의 제품명이나 제조사를 넣으면 다시 찾습니다.
        </p>
        <form className={styles.retry} onSubmit={retry}>
          <label className="field">
            <span>제품명</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required />
          </label>
          <label className="field">
            <span>제조사 (선택)</span>
            <input value={company} onChange={(e) => setCompany(e.target.value)} maxLength={120} />
          </label>
          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}
          <button className="btn primary" disabled={busy || !name.trim()}>
            <Icon name="search" /> {busy ? '찾는 중' : '같은 문구로 다시 찾기'}
          </button>
        </form>
      </div>
      <AdLines title="보류한 문구" lines={review.held_claims.map((c) => c.text)} held />
    </section>
  );
}

function Functions({ text, compact = false }: { text: string; compact?: boolean }) {
  const lines = text
    .split(/\r?\n|(?=[①-⑳])/)
    .map((line) => line.trim())
    .filter(Boolean);
  return (
    <div className={styles.functions} data-compact={compact}>
      <h2>신고된 인정 기능성</h2>
      {lines.length ? (
        <ul>
          {lines.slice(0, compact ? 4 : undefined).map((line, i) => (
            <li key={i}>{line}</li>
          ))}
          {compact && lines.length > 4 && <li>외 {lines.length - 4}개</li>}
        </ul>
      ) : (
        <p>신고 자료에 인정 기능성이 비어 있습니다. 문구는 근거 부족으로 보류됩니다.</p>
      )}
    </div>
  );
}
