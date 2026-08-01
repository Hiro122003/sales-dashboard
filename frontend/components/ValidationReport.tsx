import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  type UploadValidation,
  金額を整える,
  件数を整える,
} from "@/lib/api";

const 印: Record<string, string> = {
  ok: "✓",
  warning: "!",
  error: "✕",
};

const 色: Record<string, string> = {
  ok: "text-emerald-600",
  warning: "text-amber-600",
  error: "text-red-600",
};

/**
 * 検証レポートの表示。
 *
 * **拒否 (error) と警告 (warning) を見分けられるようにする。**
 * 拒否は取り込めない。警告は取り込めるが、ユーザーが判断する。
 */
export function ValidationReport({ 結果 }: { 結果: UploadValidation }) {
  return (
    <Card className={結果.ok ? "border-l-4 border-l-primary" : "border-l-4 border-l-accent"}>
      <CardContent className="pt-5">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <h3 className="text-base font-semibold text-ink">検証レポート</h3>
          {結果.ok ? (
            <Badge tone="ok">取り込めます</Badge>
          ) : (
            <Badge tone="error">取り込めません</Badge>
          )}
          {結果.warnings.length > 0 && (
            <Badge tone="warning">警告 {結果.warnings.length}件</Badge>
          )}
        </div>

        {/* --- 検証項目 --- */}
        <ul className="space-y-2">
          {結果.checks.map((項目) => (
            <li key={項目.name} className="flex gap-2.5 text-sm">
              <span className={`font-bold ${色[項目.status]}`}>
                {印[項目.status]}
              </span>
              <span className="w-40 shrink-0 text-ink">{項目.name}</span>
              <span className="text-muted">{項目.message}</span>
            </li>
          ))}
        </ul>

        {/* --- 読み込み内容 --- */}
        {結果.summary && (
          <div className="mt-5 rounded-md bg-gray-50 p-4">
            <div className="mb-2 text-xs font-semibold text-muted">
              読み込み内容
            </div>
            <div className="grid gap-x-8 gap-y-1.5 text-sm sm:grid-cols-2">
              <div className="flex justify-between">
                <span className="text-muted">明細数</span>
                <span className="tabular text-ink">
                  {件数を整える(結果.summary.item_count)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">契約数</span>
                <span className="tabular text-ink">
                  {件数を整える(結果.summary.contract_count)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">顧客数</span>
                <span className="tabular text-ink">
                  {件数を整える(結果.summary.customer_count)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">対象期間</span>
                <span className="tabular text-ink">
                  {結果.summary.period_from} 〜 {結果.summary.period_to}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">総売上</span>
                <span className="tabular font-semibold text-ink">
                  {金額を整える(結果.summary.total_revenue)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted">按分の行数</span>
                <span className="tabular text-ink">
                  {件数を整える(結果.summary.monthly_rows)}
                </span>
              </div>
            </div>
          </div>
        )}

        {/* --- 警告があるときの案内 --- */}
        {結果.ok && 結果.warnings.length > 0 && (
          <div className="mt-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs leading-relaxed text-amber-900">
            <strong>警告がありますが、取り込むことはできます。</strong>
            <ul className="mt-1.5 list-disc pl-4">
              {結果.warnings.map((警告) => (
                <li key={警告}>{警告}</li>
              ))}
            </ul>
            <p className="mt-1.5">
              料金体系が変わった場合など、意図した変更であればそのまま取り込んで問題ありません。
            </p>
          </div>
        )}

        {/* --- 拒否された理由 --- */}
        {!結果.ok && (
          <div className="mt-4 rounded-md border border-red-200 bg-red-50 p-3 text-xs leading-relaxed text-red-900">
            <strong>この内容では取り込めません。</strong>
            <ul className="mt-1.5 list-disc pl-4">
              {結果.errors.map((理由) => (
                <li key={理由}>{理由}</li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
