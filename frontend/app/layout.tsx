import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "レンタル売上ダッシュボード",
  description:
    "レンタル事業の売上・顧客・商品・稼働を可視化する社内向けダッシュボード (ポートフォリオ作品)",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="ja">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
