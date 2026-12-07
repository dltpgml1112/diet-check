import Link from 'next/link';
import { dateText } from '@/lib/review/labels';
import { read } from '@/lib/review/server';
import type { Meta } from '@/lib/review/types';
import { Account } from './account';
import styles from './site-header.module.css';

export async function SiteHeader() {
  const meta = await read<Meta>('meta').catch(() => null);
  return (
    <header className={styles.header}>
      <div className={`page ${styles.row}`}>
        <Link href="/" className={styles.logo}>
          DIET<b>:</b>CHECK
        </Link>
        <nav className={styles.nav} aria-label="주 메뉴">
          <Link href="/">새 검토</Link>
          <Link href="/history">검토 이력</Link>
        </nav>
        {meta?.data && (
          <p className={`${styles.status} num`}>
            <span className={styles.mode} data-sample={meta.llm.sample}>
              {meta.llm.sample ? '샘플 모드' : meta.llm.model}
            </span>
            <span className={styles.data}>
              신고 제품 {meta.data.row_count.toLocaleString('ko-KR')}건{meta.data.is_sample && ' (샘플)'},{' '}
              {dateText(meta.data.data_date)} 기준
            </span>
          </p>
        )}
        {meta && <Account user={meta.user} />}
      </div>
    </header>
  );
}
