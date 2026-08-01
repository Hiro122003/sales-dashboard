"use client";

import { useRef, useState } from "react";

import { バイト数を整える } from "@/lib/api";

type Props = {
  onSelect: (file: File) => void;
  選択中のファイル: File | null;
  無効?: boolean;
};

/**
 * ファイル選択。**ドラッグ&ドロップとクリック選択の両方に対応する。**
 *
 * 同じ枠でどちらもできるようにするため、
 * 見えている枠に drag/drop のイベントを付け、
 * 実際のファイル選択は非表示の <input type="file"> に任せている。
 *
 * ドラッグ中は枠線と文字で「ここに落とせる」ことを示す。
 */
export function FileDropzone({ onSelect, 選択中のファイル, 無効 }: Props) {
  const [ドラッグ中, setドラッグ中] = useState(false);
  const 入力欄 = useRef<HTMLInputElement>(null);

  // dragenter/dragleave は子要素の出入りでも発生するので、
  // 数を数えて「本当に枠から出たか」を判定する
  const 深さ = useRef(0);

  function ファイルを受け取る(files: FileList | null) {
    if (!files || files.length === 0) {
      return;
    }
    onSelect(files[0]);
  }

  const 枠の見た目 = ドラッグ中
    ? "border-primary bg-blue-50"
    : "border-gray-300 bg-white hover:border-primary hover:bg-gray-50";

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        aria-disabled={無効}
        onClick={() => {
          if (!無効) {
            入力欄.current?.click();
          }
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            入力欄.current?.click();
          }
        }}
        onDragEnter={(e) => {
          e.preventDefault();
          深さ.current += 1;
          setドラッグ中(true);
        }}
        onDragOver={(e) => {
          // これを止めないとブラウザがファイルを開いてしまう
          e.preventDefault();
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          深さ.current -= 1;
          if (深さ.current <= 0) {
            深さ.current = 0;
            setドラッグ中(false);
          }
        }}
        onDrop={(e) => {
          e.preventDefault();
          深さ.current = 0;
          setドラッグ中(false);
          if (!無効) {
            ファイルを受け取る(e.dataTransfer.files);
          }
        }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-12 text-center transition ${枠の見た目} ${
          無効 ? "pointer-events-none opacity-60" : ""
        }`}
        data-testid="dropzone"
      >
        {ドラッグ中 ? (
          <p className="text-sm font-semibold text-primary">
            ここに落としてください
          </p>
        ) : (
          <>
            <p className="text-sm font-semibold text-ink">
              Excelファイルをドラッグ&ドロップ
            </p>
            <p className="mt-1.5 text-xs text-muted">
              またはクリックしてファイルを選択
            </p>
            <p className="mt-3 text-[11px] text-muted">
              .xlsx のみ / 20MBまで（.xlsm は受け付けません）
            </p>
          </>
        )}
      </div>

      {/* 実際の選択はこの非表示の input が担う */}
      <input
        ref={入力欄}
        type="file"
        accept=".xlsx"
        className="hidden"
        onChange={(e) => {
          ファイルを受け取る(e.target.files);
          // 同じファイルを選び直せるように値を消す
          e.target.value = "";
        }}
      />

      {選択中のファイル && (
        <div className="mt-3 flex items-center gap-2 text-sm text-ink">
          <span className="font-medium">{選択中のファイル.name}</span>
          <span className="text-xs text-muted">
            {バイト数を整える(選択中のファイル.size)}
          </span>
        </div>
      )}
    </div>
  );
}
