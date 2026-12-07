'use client';

import { useRouter } from 'next/navigation';
import { useRef, useState, type FormEvent } from 'react';
import { createReview, messageOf, newKey } from '@/lib/review/client';
import type { Sample } from '@/lib/review/types';
import { Icon } from './icons';
import styles from './start-form.module.css';

const MAX_AD = 4000;

interface Props {
  samples: Sample[];
  needsLogin: boolean;
}

export function StartForm({ samples, needsLogin }: Props) {
  const router = useRouter();
  const [product, setProduct] = useState('');
  const [company, setCompany] = useState('');
  const [ad, setAd] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  // 응답을 못 받고 다시 눌러도 같은 검수로 저장되도록 내용이 바뀔 때만 키를 새로 만든다.
  const saved = useRef({ content: '', key: '' });

  async function open(source: string, body: { product_query: string; company: string; ad_text: string }) {
    const content = JSON.stringify(body);
    if (saved.current.content !== content) saved.current = { content, key: newKey() };
    setBusy(source);
    setError('');
    try {
      const review = await createReview({ ...body, idempotency_key: saved.current.key });
      saved.current = { content: '', key: '' };
      router.push(`/reviews/${review.id}`);
    } catch (e) {
      setError(messageOf(e));
      setBusy(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void open('form', { product_query: product.trim(), company: company.trim(), ad_text: ad });
  }

  if (needsLogin) {
    return (
      <section className={`page ${styles.login}`}>
        <p>검토 이력은 로그인한 담당자별로 저장합니다.</p>
        <a className="btn primary" href="/accounts/login/?next=/">
          로그인
        </a>
      </section>
    );
  }

  return (
    <div className={`page ${styles.grid}`} id="text">
      <form className={styles.form} onSubmit={submit}>
        <h2>글로 넣기</h2>
        <div className={styles.pair}>
          <label className="field">
            <span>제품명</span>
            <input
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              maxLength={120}
              required
              placeholder="신고된 제품명이나 광고에 적힌 이름"
            />
          </label>
          <label className="field">
            <span>제조사 (선택)</span>
            <input
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              maxLength={120}
              placeholder="이름이 같은 제품을 가릴 때"
            />
          </label>
        </div>
        <label className="field">
          <span>광고 문구</span>
          <textarea
            value={ad}
            onChange={(e) => setAd(e.target.value)}
            maxLength={MAX_AD}
            rows={6}
            required
            placeholder="상세 페이지나 배너에 쓴 문구를 그대로 붙여 넣으세요. 줄마다 따로 검토합니다."
          />
        </label>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <div className={styles.actions}>
          <button className="btn primary" disabled={busy !== null}>
            {busy === 'form' ? '제품을 찾는 중' : '제품 확인하기'}
          </button>
        </div>
      </form>

      {samples.length > 0 && (
        <section className={styles.samples} aria-labelledby="samples-title">
          <h2 id="samples-title">예시로 바로 열기</h2>
          <p>광고 문구는 시연용으로 지어낸 것이고, 제품과 근거는 식약처 공개 자료입니다.</p>
          <ul>
            {samples.map((sample) => (
              <li key={sample.id}>
                <button
                  type="button"
                  disabled={busy !== null}
                  aria-busy={busy === sample.id}
                  onClick={() =>
                    open(sample.id, {
                      product_query: sample.product_query,
                      company: sample.company,
                      ad_text: sample.ad_text,
                    })
                  }
                >
                  <b>{sample.title}</b>
                  <span>{sample.summary}</span>
                  <Icon name="next" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
