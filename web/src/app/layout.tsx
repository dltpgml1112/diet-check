import type { Metadata, Viewport } from 'next';
import localFont from 'next/font/local';
import { SiteHeader } from '@/components/site-header';
import './globals.css';

/** 원티드 산스(SIL OFL 1.1, `src/fonts/OFL.txt`). 파일을 같이 실어 빌드할 때 외부에서 받지 않는다. */
const wanted = localFont({
  src: '../fonts/WantedSansVariable.woff2',
  weight: '400 900',
  variable: '--font-wanted',
  display: 'swap',
});

const DESCRIPTION =
  '건강기능식품 광고 문구를 식약처 신고 자료의 인정 기능성과 대조하고, 어긋난 구절과 근거 문단을 나란히 보여 주는 검토 지원 서비스입니다.';

export const metadata: Metadata = {
  title: { default: 'DIET:CHECK 건강기능식품 광고 문구 검토', template: '%s | DIET:CHECK' },
  description: DESCRIPTION,
  applicationName: 'DIET:CHECK',
  manifest: '/manifest.webmanifest',
  // 폰 홈 화면에 넣으면 주소창 없이 앱처럼 열린다.
  appleWebApp: { capable: true, title: 'DIET:CHECK', statusBarStyle: 'black' },
};

export const viewport: Viewport = {
  themeColor: '#0c1411',
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
};

export default function RootLayout({ children }: LayoutProps<'/'>) {
  return (
    <html lang="ko" className={wanted.variable} data-scroll-behavior="smooth">
      <body>
        <SiteHeader />
        {children}
      </body>
    </html>
  );
}
