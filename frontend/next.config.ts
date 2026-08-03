import type { NextConfig } from "next";

/**
 * 開発と本番でモードを変える。
 *
 * 開発 (next dev)
 *   Next.js の開発サーバが :3000 で動き、/api と /dash を :8000 へ転送する。
 *   ブラウザから見て同一オリジンになるので CORS を気にせずに済む。
 *
 * 本番 (BUILD_STATIC=true next build)
 *   静的なHTML/JSだけを out/ に書き出し、**FastAPI が配信する**。
 *   同じサーバから配られるので /api も /dash も最初から同一オリジンであり、
 *   転送設定そのものが不要になる (静的書き出しでは rewrites は使えない)。
 *   これにより本番は Python 1プロセスだけで動き、Node のランタイムが要らない。
 */
const 静的書き出し = process.env.BUILD_STATIC === "true";

const nextConfig: NextConfig = {
  // ホームディレクトリにも package-lock.json があると、
  // Next.js がそちらをワークスペースの起点だと誤認して警告を出す。
  // この frontend/ が起点であることを明示しておく。
  turbopack: {
    root: import.meta.dirname,
  },

  ...(静的書き出し
    ? {
        // 静的なHTML/JSを out/ に書き出す
        output: "export" as const,
        // /about を about/index.html として出す。
        // FastAPI の StaticFiles(html=True) がそのままディレクトリを解決できる
        trailingSlash: true,
        images: { unoptimized: true },
      }
    : {
        async rewrites() {
          const バックエンド =
            process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

          return [
            { source: "/dash/:path*", destination: `${バックエンド}/dash/:path*` },
            { source: "/api/:path*", destination: `${バックエンド}/api/:path*` },
            { source: "/docs", destination: `${バックエンド}/docs` },
            { source: "/openapi.json", destination: `${バックエンド}/openapi.json` },
          ];
        },
      }),
};

export default nextConfig;
