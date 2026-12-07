import type { Metadata } from 'next';
import Link from 'next/link';
import { VerdictIcon } from '@/components/icons';
import { PhotoCleanup } from '@/components/photo-cleanup';
import { dateTimeText, VERDICT_SHORT } from '@/lib/review/labels';
import { read } from '@/lib/review/server';
import type { HistoryPage, HistoryRow, Meta } from '@/lib/review/types';
import styles from './page.module.css';

export const metadata: Metadata = { title: '검토 이력' };

export default async function History({ searchParams }: PageProps<'/history'>) {
  const page = Math.max(1, Number((await searchParams).page) || 1);
  const [history, meta] = await Promise.all([read<HistoryPage>(`reviews?page=${page}`), read<Meta>('meta')]);
  if (!history) {
    return (
      <main className={`page ${styles.main}`}>
        <h1>검토 이력</h1>
        <p className={styles.empty}>로그인한 담당자의 이력만 보여 줍니다.</p>
        <a className="btn primary" href="/accounts/login/?next=/history">
          로그인
        </a>
      </main>
    );
  }
  const last = Math.max(1, Math.ceil(history.total / history.page_size));
  return (
    <main className={`page ${styles.main}`}>
      <h1>
        검토 이력 <span className="num">{history.total}건</span>
      </h1>
      {!meta?.user && (
        <p className={styles.owner}>
          이 브라우저에서 만든 검수만 보입니다. <a href="/accounts/login/?next=/history">로그인</a>하면 담당자 계정에
          남습니다.
        </p>
      )}
      {history.reviews.length === 0 ? (
        <>
          <p className={styles.empty}>저장된 검수가 없습니다. 문구를 검토하면 여기에 남습니다.</p>
          <Link className="btn primary" href="/">
            새 검토
          </Link>
        </>
      ) : (
        <ul className={styles.list}>
          {history.reviews.map((review) => (
            <li key={review.id}>
              <Link href={`/reviews/${review.id}`}>
                <Row review={review} />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {last > 1 && (
        <nav className={styles.pages} aria-label="이력 쪽">
          {page > 1 && <Link href={`/history?page=${page - 1}`}>이전</Link>}
          <span className="num">
            {page} / {last}
          </span>
          {page < last && <Link href={`/history?page=${page + 1}`}>다음</Link>}
        </nav>
      )}
      {history.reviews.length > 0 && <PhotoCleanup />}
    </main>
  );
}

function Row({ review }: { review: HistoryRow }) {
  const { latest } = review;
  return (
    <>
      <span className={styles.what}>
        <b>{review.product?.name ?? review.product_query}</b>
        <span>{review.product?.company ?? review.match_note}</span>
      </span>
      <span className={styles.ad}>{review.ad_text.split('\n').filter(Boolean).slice(0, 2).join(' / ')}</span>
      {latest ? (
        <span className={`${styles.counts} num`}>
          {(
            [
              ['OVERREACH', latest.overreach],
              ['ALIGNED', latest.aligned],
              ['HOLD', latest.held],
            ] as const
          ).map(([verdict, count]) => (
            <span key={verdict} data-verdict={verdict}>
              <VerdictIcon verdict={verdict} size={13} /> {VERDICT_SHORT[verdict]} {count}
            </span>
          ))}
          <small>
            {latest.method_label}
            {latest.provider === 'sample' && ' (샘플)'}
            {latest.decided > 0 && `, 사람 판정 ${latest.decided}`}
          </small>
        </span>
      ) : (
        <span className={styles.status}>{review.status_label}</span>
      )}
      <time className="num" dateTime={review.created_at}>
        {dateTimeText(review.created_at)}
      </time>
    </>
  );
}
