'use client';

export default function ErrorPage({ retry }: { error: Error; retry: () => void }) {
  return (
    <main className="page" style={{ paddingBlock: 56 }}>
      <h1>화면을 불러오지 못했습니다</h1>
      <p style={{ margin: '10px 0 20px' }}>
        검수 서버가 켜지는 중이거나 연결이 끊겼습니다. 잠시 뒤 다시 시도해 주세요.
      </p>
      <button className="btn primary" onClick={() => retry()}>
        다시 시도
      </button>
    </main>
  );
}
