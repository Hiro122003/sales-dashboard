import { Card } from "@/components/ui/card";

type Props = {
  見出し: string;
  値: string;
  補足?: string;
  注記?: string;
  強調?: boolean;
};

/**
 * トップページのKPIカード。
 *
 * 注記の欄を必ず用意しているのは、
 * 「その数字がどういう条件のものか」を添えられるようにするため
 * (例: 継続収益比率は対象期間によって値が変わる)。
 */
export function KpiCard({ 見出し, 値, 補足, 注記, 強調 }: Props) {
  return (
    <Card className="flex-1 min-w-[200px] p-5">
      <div className="text-xs text-muted">{見出し}</div>
      <div
        className={`tabular mt-1.5 text-2xl font-bold ${
          強調 ? "text-primary" : "text-ink"
        }`}
      >
        {値}
      </div>
      {補足 && <div className="mt-1.5 text-xs text-ink">{補足}</div>}
      {注記 && <div className="mt-1 text-[11px] text-muted">{注記}</div>}
    </Card>
  );
}
