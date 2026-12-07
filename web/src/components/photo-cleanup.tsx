'use client';

import { useState } from 'react';
import { clearPhotos, KEEP } from '@/lib/review/photo-store';
import styles from './photo-cleanup.module.css';

/** 사진은 서버에 없으므로 지우는 일도 이 기기에서 한다. */
export function PhotoCleanup() {
  const [state, setState] = useState<'kept' | 'cleared' | 'failed'>('kept');
  if (state === 'cleared') {
    return (
      <p className={styles.note} role="status">
        이 기기에 남은 광고 사진을 지웠습니다.
      </p>
    );
  }
  return (
    <p className={styles.note} role="status">
      {state === 'failed'
        ? '사진을 지우지 못했습니다. 브라우저 설정에서 이 사이트의 데이터를 지워 주세요.'
        : `광고 사진은 이 기기에만 최근 ${KEEP}건까지 남습니다.`}{' '}
      <button type="button" onClick={() => void clearPhotos().then((ok) => setState(ok ? 'cleared' : 'failed'))}>
        사진 지우기
      </button>
    </p>
  );
}
