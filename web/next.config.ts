import type { NextConfig } from 'next';

const API = process.env.API_URL ?? 'http://127.0.0.1:8000';

const nextConfig: NextConfig = {
  output: 'standalone',
  agentRules: false,
  // 모델이 답하는 동안에는 다음 줄이 늦게 온다. 기본값 30초면 재시도 도중에 끊긴다.
  experimental: { proxyTimeout: 180_000 },
  // Django 는 관리 화면 주소 끝에 / 를 붙인다. Next 가 떼면 둘이 서로 돌려보낸다.
  skipTrailingSlashRedirect: true,

  async rewrites() {
    return [
      { source: '/api/v1/:path*', destination: `${API}/api/v1/:path*` },
      ...['admin', 'accounts', 'static'].flatMap((root) => [
        { source: `/${root}/:path*/`, destination: `${API}/${root}/:path*/` },
        { source: `/${root}/:path*`, destination: `${API}/${root}/:path*` },
      ]),
    ];
  },

  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'Content-Security-Policy', value: "frame-ancestors 'self'" },
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
        ],
      },
    ];
  },
};

export default nextConfig;
