import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // ホームディレクトリにも package-lock.json があると、
  // Next.js がそちらをワークスペースの起点だと誤認して警告を出す。
  // この frontend/ が起点であることを明示しておく。
  turbopack: {
    root: import.meta.dirname,
  },

  // Dash の画面は FastAPI 側 (:8000) にあるので、
  // Next.js からは同じオリジンに見えるよう書き換える。
  // これで開発中も本番 (単一コンテナ) と同じ相対パスでリンクできる。
  async rewrites() {
    const バックエンド =
      process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

    return [
      { source: "/dash/:path*", destination: `${バックエンド}/dash/:path*` },
      { source: "/api/:path*", destination: `${バックエンド}/api/:path*` },
      // OpenAPI のドキュメントもバックエンド側にある
      { source: "/docs", destination: `${バックエンド}/docs` },
      { source: "/openapi.json", destination: `${バックエンド}/openapi.json` },
    ];
  },
};

export default nextConfig;
