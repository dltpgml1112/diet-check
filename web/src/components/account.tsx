'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { clearPhotos } from '@/lib/review/photo-store';
import styles from './site-header.module.css';

/** 로그인은 Django 의 화면과 세션을 그대로 쓴다. 로그아웃은 CSRF 토큰이 있는 POST 만 받는다. */
export function Account({ user }: { user: string | null }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  if (!user) {
    return (
      <a className={styles.account} href="/accounts/login/?next=/">
        로그인
      </a>
    );
  }

  async function logout() {
    setBusy(true);
    const token = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? '';
    try {
      await fetch('/accounts/logout/', { method: 'POST', headers: { 'x-csrftoken': token }, redirect: 'manual' });
    } catch {
      // 서버에 닿지 못해도 이 기기의 사진은 지운다. 로그인은 남아 있으니 화면이 다시 보여 준다.
    } finally {
      await clearPhotos();
      setBusy(false);
    }
    router.push('/');
    router.refresh();
  }

  return (
    <span className={styles.signed}>
      {user}
      <button type="button" className={styles.account} onClick={logout} disabled={busy}>
        로그아웃
      </button>
    </span>
  );
}
