import Link from "next/link";

import { KpiCard } from "@/components/KpiCard";
import { SiteHeader } from "@/components/SiteHeader";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchFromServer,
  type CategoryRow,
  type FiscalRow,
  type Kpi,
  type LastUpdated,
  金額を整える,
  件数を整える,
} from "@/lib/api";

// ダッシュボードの画面一覧。ここから各画面へ送る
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

export default async function TopPage() {
  // データ期間で絞ったKPIを取る。
  // 継続収益比率は対象期間によって変わるため、期間を明示して取得する
  const 指標 = await fetchFromServer<Kpi>(
    "/api/kpi?date_from=2024-04&date_to=2026-03",
  );
  const 年度別 = await fetchFromServer<FiscalRow[]>("/api/revenue/fiscal");
  const カテゴリ別 = await fetchFromServer<CategoryRow[]>(
    "/api/products/category",
  );
  const 最終更新 = await fetchFromServer<LastUpdated>("/api/last-updated");

  // バックエンドが動いていない場合の案内
  if (!指標) {
    return (
      <>
        <SiteHeader 現在のパス="/" />
        <main className="mx-auto max-w-6xl px-5 py-10">
          <Card>
            <CardHeader>
              <CardTitle>バックエンドに接続できません</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-ink">
                FastAPI が起動しているか確認してください。
              </p>
              <pre className="mt-3 overflow-x-auto rounded-md bg-gray-100 p-3 text-xs">
                .\.venv\Scripts\python -m uvicorn backend.app.main:app --reload
                --port 8000
              </pre>
            </CardContent>
          </Card>
        </main>
      </>
    );
  }

  // 前年比を出す
  let 前年比の文字 = "-";
  if (年度別 && 年度別.length === 2) {
    const 増減率 =
      ((年度別[1].revenue - 年度別[0].revenue) / 年度別[0].revenue) * 100;
    前年比の文字 = `${増減率 >= 0 ? "+" : ""}${増減率.toFixed(1)}%`;
  }

  return (
    <>
      <SiteHeader 現在のパス="/" />

      <main className="mx-auto max-w-6xl px-5 py-8">
        {/* --- 見出し --- */}
        <section className="mb-8">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-bold text-ink">
              レンタル事業の売上分析
            </h1>
            <Badge tone="neutral">ダミーデータ</Badge>
          </div>
          <p className="mt-2 max-w-3xl text-sm text-muted">
            2年分 (FY2024・FY2025) のレンタル契約データを集計しています。
            {最終更新 && (
              <span className="ml-1">
                データ最終更新: {最終更新.uploaded_at}
              </span>
            )}
          </p>
        </section>

        {/* --- KPI --- */}
        <section className="mb-4 flex flex-wrap gap-4">
          <KpiCard
            見出し="総売上 (2年分)"
            値={金額を整える(指標.total_revenue)}
            補足={`明細計 ${金額を整える(指標.line_total)} + 配送料 ${金額を整える(
              指標.shipping_fee,
            )}`}
            強調
          />
          <KpiCard
            見出し="契約数"
            値={`${件数を整える(指標.contract_count)}件`}
            補足={`顧客 ${件数を整える(指標.customer_count)} / 明細 ${件数を整える(
              指標.item_count,
            )}件`}
          />
          <KpiCard
            見出し="平均契約額"
            値={金額を整える(指標.avg_contract)}
            補足="1契約あたり"
          />
          <KpiCard
            見出し="前年度比 (売上)"
            値={前年比の文字}
            補足="FY2024 → FY2025"
          />
          <KpiCard
            見出し="継続収益の比率"
            値={`${指標.recurring_ratio.toFixed(1)}%`}
            補足={`初期費用 ${指標.initial_ratio.toFixed(1)}%`}
            注記={`対象: ${指標.ratio_period.start} 〜 ${指標.ratio_period.end} に計上される分`}
          />
        </section>

        {/* --- 読み方の前提 --- */}
        <section className="mb-8">
          <Card className="border-l-4 border-l-sub">
            <CardContent className="pt-4 text-sm leading-relaxed text-ink">
              <strong>売上は「明細計 + 配送料」で算出しています。</strong>
              <p className="mt-1.5 text-muted">
                元データの「契約金額合計」列は契約単位の値が全明細行にコピーされた派生列で、
                そのまま合計すると 84.4億円 と実際の 4.20倍
                に膨らみます。この列はDBに保持していません。
                配送料は契約単位の費目なので、商品・カテゴリ別の集計には含めていません
                (按分もしていません)。
              </p>
            </CardContent>
          </Card>
        </section>

        {/* --- カテゴリ別のハイライト --- */}
        {カテゴリ別 && (
          <section className="mb-8">
            <h2 className="mb-3 text-lg font-semibold text-ink">
              カテゴリ別の内訳
            </h2>
            <div className="flex flex-wrap gap-4">
              {カテゴリ別.map((行) => (
                <Card key={行.category} className="min-w-[220px] flex-1 p-5">
                  <div className="text-xs text-muted">{行.category}</div>
                  <div className="tabular mt-1 text-xl font-bold text-ink">
                    {金額を整える(行.revenue)}
                  </div>
                  <div className="mt-2 text-xs text-muted">
                    売上の {行.revenue_share.toFixed(1)}% / 明細数の{" "}
                    {行.item_share.toFixed(1)}%
                  </div>
                </Card>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted">
              機材は明細数14%で売上46%。件数と金額で順位が逆転します。
              なおこの合計は明細計のみで、配送料を含みません。
            </p>
          </section>
        )}

        {/* --- ダッシュボードへの導線 --- */}
        <section className="mb-8">
          <h2 className="mb-3 text-lg font-semibold text-ink">
            ダッシュボード
          </h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {画面一覧.map((画面) => (
              <a
                key={画面.パス}
                href={画面.パス}
                className="no-underline"
              >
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
