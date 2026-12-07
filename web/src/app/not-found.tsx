import Link from 'next/link';

export default function NotFound() {
  return (
    <main className="page" style={{ paddingBlock: 56 }}>
      <h1>검수를 찾을 수 없습니다</h1>
      <p style={{ margin: '10px 0 20px' }}>
        주소가 틀렸거나 다른 브라우저에서 만든 검수입니다. 데모에서는 만든 브라우저에서만 다시 열립니다.
      </p>
      <Link className="btn primary" href="/">
        새 검토
      </Link>
    </main>
  );
}
