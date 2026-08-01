"use client";

import { useEffect, useState } from "react";

import { FileDropzone } from "@/components/FileDropzone";
import { SiteHeader } from "@/components/SiteHeader";
import { ValidationReport } from "@/components/ValidationReport";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  type UploadHistoryRow,
  type UploadResult,
  type UploadValidation,
  バイト数を整える,
  件数を整える,
  金額を整える,
} from "@/lib/api";

/**
 * データ取り込み画面。
 *
 * ★必ず2段階★
 *   ① ファイルを選ぶ
 *   ② 検証する (validate) — DBには触らない
 *   ③ 検証レポートを見る
 *   ④ 「取り込む」を押す
 *   ⑤ 取り込む (commit)
 *
 * 検証を飛ばして取り込む導線は作らない。
 */

type 処理状態 = "待機" | "検証中" | "検証済み" | "取込中" | "完了";

/**
 * 進捗を取りたいので fetch ではなく XMLHttpRequest を使う。
 * fetch はアップロードの進捗を取れないため。
 */
function 送信する<T>(
  url: string,
  file: File,
  on進捗: (割合: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const フォーム = new FormData();
    フォーム.append("file", file);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        on進捗(Math.round((e.loaded / e.total) * 100));
      }
    };

    xhr.onload = () => {
      try {
        const 中身 = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(中身 as T);
        } else {
          reject(new Error(中身.detail ?? `HTTP ${xhr.status}`));
        }
      } catch {
        reject(new Error(`応答を読み取れませんでした (HTTP ${xhr.status})`));
      }
    };

    xhr.onerror = () => reject(new Error("通信に失敗しました"));
    xhr.send(フォーム);
  });
}

export default function UploadPage() {
  const [ファイル, setファイル] = useState<File | null>(null);
  const [状態, set状態] = useState<処理状態>("待機");
  const [進捗, set進捗] = useState(0);
  const [検証結果, set検証結果] = useState<UploadValidation | null>(null);
  const [取込結果, set取込結果] = useState<UploadResult | null>(null);
  const [エラー, setエラー] = useState<string | null>(null);
  const [履歴, set履歴] = useState<UploadHistoryRow[]>([]);

  async function 履歴を読み直す() {
    try {
      const 応答 = await fetch("/api/upload/history?limit=10");
      if (応答.ok) {
        set履歴(await 応答.json());
      }
    } catch {
      // 履歴が取れなくても本筋の操作は続けられるので無視する
    }
  }

  useEffect(() => {
    履歴を読み直す();
  }, []);

  function 選び直す(選ばれたファイル: File) {
    setファイル(選ばれたファイル);
    set検証結果(null);
    set取込結果(null);
    setエラー(null);
    set状態("待機");
    set進捗(0);
  }

  async function 検証する() {
    if (!ファイル) return;

    set状態("検証中");
    set進捗(0);
    setエラー(null);
    set取込結果(null);

    try {
      const 結果 = await 送信する<UploadValidation>(
        "/api/upload/validate",
        ファイル,
        set進捗,
      );
      set検証結果(結果);
      set状態("検証済み");
    } catch (e) {
      setエラー(e instanceof Error ? e.message : "検証に失敗しました");
      set状態("待機");
    }
  }

  async function 取り込む() {
    if (!ファイル) return;

    set状態("取込中");
    set進捗(0);
    setエラー(null);

    try {
      const 結果 = await 送信する<UploadResult>(
        "/api/upload/commit",
        ファイル,
        set進捗,
      );
      set取込結果(結果);
      set状態("完了");
      履歴を読み直す();
    } catch (e) {
      setエラー(e instanceof Error ? e.message : "取り込みに失敗しました");
      set状態("検証済み");
    }
  }

  const 処理中 = 状態 === "検証中" || 状態 === "取込中";

  return (
    <>
      <SiteHeader 現在のパス="/upload" />

      <main className="mx-auto max-w-4xl px-5 py-8">
        <h1 className="mb-2 text-2xl font-bold text-ink">データ取り込み</h1>
        <p className="mb-6 text-sm text-muted">
          Excelファイルを取り込んでダッシュボードのデータを差し替えます。
          <strong className="text-ink">
            　いきなり取り込まず、まず検証してレポートを確認します。
          </strong>
        </p>

        {/* --- ① ファイル選択 --- */}
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>① ファイルを選ぶ</CardTitle>
          </CardHeader>
          <CardContent>
            <FileDropzone
              onSelect={選び直す}
              選択中のファイル={ファイル}
              無効={処理中}
            />
          </CardContent>
        </Card>

        {/* --- ② 検証 --- */}
        <Card className="mb-4">
          <CardHeader>
            <CardTitle>② 検証する</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="mb-3 text-xs text-muted">
              この段階ではデータベースに一切触りません。
              金額式・按分の合計・商品マスタとの整合を確かめます。
            </p>
            <Button onClick={検証する} disabled={!ファイル || 処理中}>
              {状態 === "検証中" ? "検証中..." : "検証する"}
            </Button>
          </CardContent>
        </Card>

        {/* --- 進捗 --- */}
        {処理中 && (
          <Card className="mb-4">
            <CardContent className="pt-5">
              <div className="mb-2 flex justify-between text-xs text-muted">
                <span>
                  {状態 === "検証中" ? "検証しています" : "取り込んでいます"}
                </span>
                <span className="tabular">{進捗}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-gray-200">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: `${進捗}%` }}
                />
              </div>
              {進捗 === 100 && (
                <p className="mt-2 text-xs text-muted">
                  サーバ側で処理しています...
                </p>
              )}
            </CardContent>
          </Card>
        )}

        {/* --- エラー --- */}
        {エラー && (
          <Card className="mb-4 border-l-4 border-l-accent">
            <CardContent className="pt-5 text-sm text-red-700">
              {エラー}
            </CardContent>
          </Card>
        )}

        {/* --- ③ 検証レポート --- */}
        {検証結果 && (
          <div className="mb-4">
            <ValidationReport 結果={検証結果} />
          </div>
        )}

        {/* --- ④ 取り込み --- */}
        {検証結果?.ok && 状態 !== "完了" && (
          <Card className="mb-4">
            <CardHeader>
              <CardTitle>④ 取り込む</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-3 text-xs leading-relaxed text-muted">
                既存のデータは<strong className="text-ink">全置換</strong>
                されます。取り込み前に
                <code className="mx-1 rounded bg-gray-100 px-1">
                  data/backup/
                </code>
                へ自動でバックアップを取ります。
                途中で数字が合わなければ取り消して元のデータを保持します。
              </p>
              <Button onClick={取り込む} disabled={処理中}>
                {状態 === "取込中" ? "取り込み中..." : "取り込む"}
              </Button>
            </CardContent>
          </Card>
        )}

        {/* --- ⑤ 結果 --- */}
        {取込結果 && (
          <Card
            className={`mb-4 border-l-4 ${
              取込結果.success ? "border-l-graph-green" : "border-l-accent"
            }`}
          >
            <CardContent className="pt-5">
              <div className="mb-2 flex items-center gap-3">
                <h3 className="text-base font-semibold text-ink">
                  {取込結果.success ? "取り込みました" : "取り込めませんでした"}
                </h3>
                <Badge tone={取込結果.success ? "ok" : "error"}>
                  {取込結果.success ? "成功" : "失敗"}
                </Badge>
              </div>
              <p className="text-sm text-muted">{取込結果.message}</p>

              {取込結果.backup_path && (
                <p className="mt-2 text-xs text-muted">
                  バックアップ: {取込結果.backup_path}
                </p>
              )}

              {取込結果.success && (
                <div className="mt-4 flex flex-wrap gap-3">
                  <a
                    href="/dash/revenue"
                    className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-white no-underline hover:opacity-90"
                  >
                    ダッシュボードで確認する
                  </a>
                  <a
                    href="/api/report/pptx"
                    className="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-ink no-underline hover:bg-gray-50"
                  >
                    レポートを作り直してダウンロード
                  </a>
                </div>
              )}
            </CardContent>
          </Card>
        )}

        {/* --- 履歴 --- */}
        <Card>
          <CardHeader>
            <CardTitle>取り込み履歴</CardTitle>
          </CardHeader>
          <CardContent>
            {履歴.length === 0 ? (
              <p className="text-sm text-muted">まだ履歴がありません。</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-gray-200 text-left text-xs text-muted">
                      <th className="py-2 pr-4 font-medium">日時</th>
                      <th className="py-2 pr-4 font-medium">ファイル</th>
                      <th className="py-2 pr-4 text-right font-medium">明細数</th>
                      <th className="py-2 pr-4 text-right font-medium">総売上</th>
                      <th className="py-2 font-medium">結果</th>
                    </tr>
                  </thead>
                  <tbody>
                    {履歴.map((行) => (
                      <tr key={行.id} className="border-b border-gray-100">
                        <td className="tabular py-2 pr-4 text-xs text-muted">
                          {行.uploaded_at}
                        </td>
                        <td className="py-2 pr-4 text-xs text-ink">
                          {行.filename}
                          {行.file_size && (
                            <span className="ml-1.5 text-muted">
                              ({バイト数を整える(行.file_size)})
                            </span>
                          )}
                        </td>
                        <td className="tabular py-2 pr-4 text-right text-xs">
                          {件数を整える(行.item_count)}
                        </td>
                        <td className="tabular py-2 pr-4 text-right text-xs">
                          {金額を整える(行.total_revenue)}
                        </td>
                        <td className="py-2">
                          <Badge
                            tone={行.status === "success" ? "ok" : "error"}
                          >
                            {行.status === "success" ? "成功" : "失敗"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </main>
    </>
  );
}
