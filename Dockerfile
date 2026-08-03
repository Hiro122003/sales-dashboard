# レンタル売上ダッシュボード — 単一コンテナ・URLは1つ
#
# FastAPI が3つをまとめて配信する。
#     /        Next.js の静的書き出し
#     /dash/*  Dash (a2wsgi でマウント)
#     /api/*   JSON API
#
# ★Node はビルドにしか使わない★
# 静的書き出しなので実行時に Node のランタイムは要らない。
# 最終イメージは Python だけになり、小さく・起動も速い。
#
# ★データは永続化しない★
# 付属のダミーデータをイメージに焼き込む。アップロードは一時的にだけ反映され、
# コンテナを再起動すると初期状態に戻る (ポートフォリオのデモとして割り切った判断)。


# ==============================================================
# 1段目: フロントエンドを静的書き出しする
# ==============================================================
FROM node:22-slim AS frontend

WORKDIR /build

# 依存だけを先に入れる。package.json が変わらない限り
# この層はキャッシュされ、2回目以降のビルドが速くなる
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./

# BUILD_STATIC=true のとき next.config.ts が output:"export" に切り替わる
ENV BUILD_STATIC=true
RUN npm run build


# ==============================================================
# 2段目: 実行イメージ (Python のみ)
# ==============================================================
FROM python:3.12-slim

# Python の基本設定
#   PYTHONDONTWRITEBYTECODE … .pyc を作らない (イメージを汚さない)
#   PYTHONUNBUFFERED        … ログを即座に出す (コンテナのログで見えるように)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8

WORKDIR /app

# 依存だけを先に入れてキャッシュを効かせる
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# アプリ本体
COPY backend/ ./backend/
# ファイル名が日本語なので、ビルダー側の文字コード差を避けてglobで指定する
COPY data/*.xlsx ./data/

# 1段目で作った静的ファイルを持ってくる
COPY --from=frontend /build/out ./frontend/out

# ★ビルド時にDBとレポートを作っておく★
# 起動時に作ると初回アクセスが遅くなるため。
# load_excel.py は検算に通らなければ失敗するので、
# 数字が壊れたイメージはそもそもビルドできない
RUN python backend/scripts/load_excel.py \
 && python backend/scripts/export_report.py

# 実行用の一般ユーザーを作る (rootで動かさない)
RUN useradd --create-home --uid 1000 appuser \
 && chown -R appuser:appuser /app
USER appuser

# 参考値。実際に待ち受けるポートは環境変数 PORT で決まる
EXPOSE 8000

# Render などは待ち受けポートを環境変数 PORT で指定してくる。
# シェル形式にして ${PORT} を展開できるようにする (指定が無ければ8000)
CMD uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}
