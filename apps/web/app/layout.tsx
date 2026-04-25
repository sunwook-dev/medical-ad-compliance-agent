import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: '의료 광고 AI 어시스턴트',
  description: '한국 의료/미용 광고 규제 준수 검사기 + 광고 크리에이티브 생성기',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className="bg-slate-50 min-h-screen">{children}</body>
    </html>
  );
}
