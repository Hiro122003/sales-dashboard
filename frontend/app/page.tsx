import Link from "next/link";

import { SiteHeader } from "@/components/SiteHeader";
import { TopDashboard } from "@/components/TopDashboard";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * トップページ。
 *
 * ★このページは静的★
 * 数字は TopDashboard がブラウザ側で取得する。
 * サーバー側で取ると動的ページになり、静的書き出しができなくなるため
 * (静的にできれば FastAPI が配信でき、本番は Python 1プロセスで済む)。
 */

// ダッシュボードの画面一覧
const 画面一覧 = [
  {
    パス: "/dash/revenue",
    名前: "売上サマリー",
    説明: "月次推移・年度比較・増減分解。契約ベースと按分ベースを切り替えられます",
  },
  {
    パス: "/dash/products",
    名前: "商品分析",
    説明: "ABC分析・カテゴリ構成・稼働台数。件数と金額で順位が逆転する様子が見えます",
  },
  {
    パス: "/dash/customers",
    名前: "顧客分析",
    説明: "集中度カーブ・上位顧客・地域別。少数の法人への依存度が分かります",
  },
  {
    パス: "/dash/utilization",
    名前: "稼働・継続",
    説明: "稼働台数の推移・延長率・コホート。打ち切りの扱いを明示しています",
  },
  {
    パス: "/dash/ml",
    名前: "併売分析",
    説明: "共起行列・アソシエーションルール・ネットワーク図。顧客区分で切り替えられます",
  },
];

export default function TopPage() {
  return (
    <>
      <SiteHeader 現在のパス="/" />

      <main className="mx-auto max-w-6xl px-5 py-8">
        {/* --- 見出し --- */}
        <section className="mb-6">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-ink">
              レンタル事業の売上分析
            </h1>
            <Badge tone="neutral">ダミーデータ</Badge>
          </div>
          <p className="mt-2 max-w-3xl text-sm text-muted">
            2年分 (FY2024・FY2025) のレンタル契約データを集計しています。
          </p>
        </section>

        {/* --- 数字まわり (ブラウザ側で取得) --- */}
        <TopDashboard />

        {/* --- ダッシュボードへの導線 --- */}
        <section className="mb-8">
          <h2 className="mb-3 text-lg font-semibold text-ink">ダッシュボード</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {画面一覧.map((画面) => (
              <a key={画面.パス} href={画面.パス} className="no-underline">
                <Card className="h-full transition hover:border-primary hover:shadow-md">
                  <CardHeader>
                    <CardTitle>{画面.名前}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-xs leading-relaxed text-muted">
                      {画面.説明}
                    </p>
                  </CardContent>
                </Card>
              </a>
            ))}
          </div>
        </section>

        {/* --- 操作 --- */}
        <section className="flex flex-wrap gap-3">
          <a
            href="/api/report/pptx"
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white no-underline hover:opacity-90"
          >
            レポート出力 (PowerPoint)
          </a>
          <Link
            href="/upload"
            className="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-ink no-underline hover:bg-gray-50"
          >
            データを取り込む
          </Link>
          <a
            href="/docs"
            className="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-ink no-underline hover:bg-gray-50"
          >
            API仕様 (OpenAPI)
          </a>
        </section>
      </main>
    </>
  );
}
