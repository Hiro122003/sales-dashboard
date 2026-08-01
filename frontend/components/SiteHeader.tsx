import Link from "next/link";

const リンク一覧 = [
  { href: "/", 表示名: "トップ" },
  { href: "/about", 表示名: "このプロジェクトについて" },
  { href: "/upload", 表示名: "データ取り込み" },
];

/**
 * Next.js側の共通ヘッダー。
 *
 * Dashの画面 (/dash/*) は別アプリなので、こちらのヘッダーは付かない。
 * 行き来できるようにダッシュボードへのリンクを置いている。
 */
export function SiteHeader({ 現在のパス }: { 現在のパス: string }) {
  return (
    <header className="border-b border-gray-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-3.5">
        <Link href="/" className="text-lg font-bold text-ink no-underline">
          レンタル売上ダッシュボード
        </Link>

        <nav className="flex flex-wrap items-center gap-1">
          {リンク一覧.map((リンク) => {
            const 選択中 = リンク.href === 現在のパス;
            return (
              <Link
                key={リンク.href}
                href={リンク.href}
                className={`rounded-md px-3 py-1.5 text-sm no-underline ${
                  選択中
                    ? "bg-primary font-semibold text-white"
                    : "text-ink hover:bg-gray-100"
                }`}
              >
                {リンク.表示名}
              </Link>
            );
          })}

          {/* Dash は FastAPI 側で動いているので通常のリンクにする */}
          <a
            href="/dash/revenue"
            className="ml-2 rounded-md bg-graph-green px-3 py-1.5 text-sm font-semibold text-white no-underline hover:opacity-90"
          >
            ダッシュボードを開く
          </a>
        </nav>
      </div>
    </header>
  );
}
