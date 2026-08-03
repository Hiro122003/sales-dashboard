"use client";

import { useEffect, useState } from "react";

import { KpiCard } from "@/components/KpiCard";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type CategoryRow,
  type FiscalRow,
  type Kpi,
  type LastUpdated,
  金額を整える,
  件数を整える,
} from "@/lib/api";

/**
 * トップページの数字まわり。**ブラウザ側で取得する。**
 *
 * サーバーコンポーネントで取得するとページが動的になり、
 * Next.js を静的書き出し (output: "export") にできない。
 * 静的にできれば FastAPI が配信でき、本番は Python 1プロセスで済む
 * (Node のランタイムが不要になり、イメージが小さく起動も速い)。
 *
 * ここで取る数字は画面表示のためだけのものなので、
 * サーバー側で描画する必要がない。
 */

type 取得結果 = {
  指標: Kpi | null;
  年度別: FiscalRow[] | null;
  カテゴリ別: CategoryRow[] | null;
  最終更新: LastUpdated | null;
};

async function 取ってくる(パス: string) {
  try {
    // 本番は FastAPI が同じオリジンで配信し、開発中は next.config の
    // rewrites が転送するので、どちらも相対パスでよい
    const 応答 = await fetch(パス);
    if (!応答.ok) {
      return null;
    }
    return await 応答.json();
  } catch {
    return null;
  }
}

export function TopDashboard() {
  const [データ, setデータ] = useState<取得結果 | null>(null);
  const [読み込み中, set読み込み中] = useState(true);

  useEffect(() => {
    async function まとめて取る() {
      const [指標, 年度別, カテゴリ別, 最終更新] = await Promise.all([
        取ってくる("/api/kpi?date_from=2024-04&date_to=2026-03"),
        取ってくる("/api/revenue/fiscal"),
        取ってくる("/api/products/category"),
        取ってくる("/api/last-updated"),
      ]);

      setデータ({ 指標, 年度別, カテゴリ別, 最終更新 });
      set読み込み中(false);
    }

    まとめて取る();
  }, []);

  // --- 読み込み中 ---
  if (読み込み中) {
    return (
      <div className="mb-8 flex flex-wrap gap-4">
        {[0, 1, 2, 3, 4].map((番号) => (
          <Card key={番号} className="h-28 min-w-[200px] flex-1 animate-pulse bg-gray-100" />
        ))}
      </div>
    );
  }

  // --- バックエンドに繋がらない ---
  if (!データ?.指標) {
    return (
      <Card className="mb-8 border-l-4 border-l-accent">
        <CardHeader>
          <CardTitle>バックエンドに接続できません</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-ink">
            FastAPI が起動しているか確認してください。
          </p>
          <pre className="mt-3 overflow-x-auto rounded-md bg-gray-100 p-3 text-xs">
            .\.venv\Scripts\python -m uvicorn backend.app.main:app --reload --port 8000
          </pre>
        </CardContent>
      </Card>
    );
  }

  const 指標 = データ.指標;

  // 前年比
  let 前年比の文字 = "-";
  if (データ.年度別 && データ.年度別.length === 2) {
    const 増減率 =
      ((データ.年度別[1].revenue - データ.年度別[0].revenue) /
        データ.年度別[0].revenue) *
      100;
    前年比の文字 = `${増減率 >= 0 ? "+" : ""}${増減率.toFixed(1)}%`;
  }

  return (
    <>
      {データ.最終更新 && (
        <p className="mb-4 text-sm text-muted">
          データ最終更新: {データ.最終更新.uploaded_at}
        </p>
      )}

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

      {/* --- カテゴリ別 --- */}
      {データ.カテゴリ別 && (
        <section className="mb-8">
          <h2 className="mb-3 text-lg font-semibold text-ink">
            カテゴリ別の内訳
          </h2>
          <div className="flex flex-wrap gap-4">
            {データ.カテゴリ別.map((行) => (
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
    </>
  );
}
