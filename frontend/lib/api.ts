/**
 * FastAPI (:8000) を叩くための入り口。
 *
 * URLの組み立てをここ1か所に集約する。各画面で fetch のURLを直接書かない。
 */

/** サーバ側 (Server Component) から叩くときの基点。CORSは関係しない */
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

/**
 * ブラウザ側から叩くときの基点。
 * next.config.ts の rewrites で /api を同じオリジンに見せているので、
 * 相対パスのままでよい (CORSを気にしなくて済む)。
 */
export const CLIENT_API_BASE = "";

// ---------------------------------------------------------------
// レスポンスの型 (backend/app/schemas.py と対応)
// ---------------------------------------------------------------

export type Kpi = {
  total_revenue: number;
  line_total: number;
  shipping_fee: number;
  shipping_included: boolean;
  contract_count: number;
  customer_count: number;
  item_count: number;
  avg_contract: number;
  recurring_revenue: number;
  initial_revenue: number;
  recurring_ratio: number;
  initial_ratio: number;
  ratio_period: { start: string | null; end: string | null };
};

export type FiscalRow = {
  fiscal_year: number;
  revenue: number;
  contract_count: number;
  customer_count: number;
};

export type CategoryRow = {
  category: string;
  revenue: number;
  item_count: number;
  quantity: number;
  contract_count: number;
  revenue_share: number;
  item_share: number;
};

export type LastUpdated = {
  filename: string;
  uploaded_at: string;
  item_count: number;
  contract_count: number;
  total_revenue: number;
};

export type UploadCheck = {
  name: string;
  status: "ok" | "warning" | "error";
  message: string;
};

export type UploadSummary = {
  item_count: number;
  contract_count: number;
  customer_count: number;
  total_revenue: number;
  line_total: number;
  shipping_fee: number;
  monthly_rows: number;
  period_from: string;
  period_to: string;
};

export type UploadValidation = {
  ok: boolean;
  filename: string;
  file_size: number;
  checks: UploadCheck[];
  warnings: string[];
  errors: string[];
  summary: UploadSummary | null;
};

export type UploadResult = {
  success: boolean;
  message: string;
  report: UploadValidation;
  backup_path: string | null;
};

export type UploadHistoryRow = {
  id: number;
  filename: string;
  uploaded_at: string;
  file_size: number | null;
  item_count: number | null;
  contract_count: number | null;
  total_revenue: number | null;
  status: string;
  message: string | null;
  backup_path: string | null;
};

// ---------------------------------------------------------------
// サーバ側から呼ぶ関数
// ---------------------------------------------------------------

/**
 * サーバ側でAPIを取得する。
 *
 * バックエンドが起動していないときに画面全体が落ちると原因が分かりにくいので、
 * 失敗したら null を返して呼び出し側で案内を出せるようにする。
 */
export async function fetchFromServer<T>(パス: string): Promise<T | null> {
  try {
    const 応答 = await fetch(`${API_BASE}${パス}`, {
      // ダッシュボードなので常に最新を取る
      cache: "no-store",
    });

    if (!応答.ok) {
      return null;
    }
    return (await 応答.json()) as T;
  } catch {
    // バックエンドが起動していない場合はここに来る
    return null;
  }
}

// ---------------------------------------------------------------
// 表示用の整形
// ---------------------------------------------------------------

/** 金額を読みやすい単位にする。theme.py の format_yen と揃えてある */
export function 金額を整える(金額: number | null | undefined): string {
  if (金額 === null || 金額 === undefined) {
    return "-";
  }
  if (Math.abs(金額) >= 100_000_000) {
    return `${(金額 / 100_000_000).toFixed(2)}億円`;
  }
  if (Math.abs(金額) >= 10_000) {
    return `${Math.round(金額 / 10_000).toLocaleString()}万円`;
  }
  return `${Math.round(金額).toLocaleString()}円`;
}

export function 件数を整える(件数: number | null | undefined): string {
  if (件数 === null || 件数 === undefined) {
    return "-";
  }
  return 件数.toLocaleString();
}

export function バイト数を整える(バイト数: number): string {
  if (バイト数 >= 1024 * 1024) {
    return `${(バイト数 / 1024 / 1024).toFixed(1)}MB`;
  }
  return `${Math.round(バイト数 / 1024)}KB`;
}
