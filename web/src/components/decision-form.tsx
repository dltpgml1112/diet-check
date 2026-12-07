'use client';

import { useRef, useState, type FormEvent } from 'react';
import { messageOf, newKey, saveDecision } from '@/lib/review/client';
import { dateTimeText, VERDICT_SHORT } from '@/lib/review/labels';
import type { Claim, Decision, Verdict } from '@/lib/review/types';
import { VerdictIcon } from './icons';
import styles from './decision-form.module.css';

/** 사람의 판정. 모델 결과를 덮어쓰지 않고 그 아래에 쌓는다. */
export function DecisionForm({ claim, onSaved }: { claim: Claim; onSaved: (decision: Decision) => void }) {
  const [verdict, setVerdict] = useState<Verdict>(claim.decisions.at(-1)?.verdict ?? claim.verdict);
  const [suggestion, setSuggestion] = useState(claim.suggestion);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const saved = useRef({ content: '', key: '' });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body = { verdict, suggestion: verdict === 'OVERREACH' ? suggestion.trim() : '', note: note.trim() };
    const content = JSON.stringify(body);
    if (saved.current.content !== content) saved.current = { content, key: newKey() };
    setBusy(true);
    setError('');
    try {
      onSaved(await saveDecision(claim.id, { ...body, idempotency_key: saved.current.key }));
      saved.current = { content: '', key: '' };
      setNote('');
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={styles.box}>
      <h3>담당자 판정</h3>
      {claim.decisions.length > 0 && (
        <ul className={styles.log}>
          {claim.decisions.map((d) => (
            <li key={d.id}>
              <VerdictIcon verdict={d.verdict} size={13} />
              <p>
                <b>{VERDICT_SHORT[d.verdict]}</b>
                {d.suggestion && ` “${d.suggestion}”`}
                {d.note && <span>{d.note}</span>}
                <small className="num">
                  {d.reviewer}, {dateTimeText(d.created_at)}
                </small>
              </p>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={submit}>
        <fieldset className={styles.choices}>
          <legend className="sr-only">판정</legend>
          {(['ALIGNED', 'OVERREACH', 'HOLD'] as const).map((v) => (
            <label key={v} data-verdict={v}>
              <input
                type="radio"
                name={`decision-${claim.id}`}
                checked={verdict === v}
                onChange={() => setVerdict(v)}
              />
              <VerdictIcon verdict={v} size={13} /> {VERDICT_SHORT[v]}
            </label>
          ))}
        </fieldset>
        {verdict === 'OVERREACH' && (
          <label className="field">
            <span>고친 문구</span>
            <textarea rows={2} maxLength={1000} value={suggestion} onChange={(e) => setSuggestion(e.target.value)} />
          </label>
        )}
        <label className="field">
          <span>메모 (선택)</span>
          <input
            maxLength={500}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="판정 이유나 확인할 자료"
          />
        </label>
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}
        <button className="btn primary small" disabled={busy}>
          {busy ? '저장하는 중' : claim.decisions.length ? '판정 추가' : '판정 저장'}
        </button>
      </form>
    </section>
  );
}
