"""アプリ全体で使うパスと定数。

パスはすべてこのファイルで組み立てる。各モジュールで
Path(__file__).parent... を書き直さないこと (基準点がずれる事故を防ぐため)。
"""

import os
from pathlib import Path

# このファイルは backend/app/config.py にある。
# parents[0] = app / parents[1] = backend / parents[2] = プロジェクト直下
BASE_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = BASE_DIR / "data"
EXCEL_PATH = DATA_DIR / "レンタル売上データ.xlsx"
DB_PATH = DATA_DIR / "rental.db"

# アップロード時にDBを退避する先 (フェーズ6で使う)
BACKUP_DIR = DATA_DIR / "backup"

# PowerPointレポートのキャッシュ置き場 (フェーズ7で使う)
CACHE_DIR = DATA_DIR / "cache"
REPORT_CACHE_PATH = CACHE_DIR / "report.pptx"

# スキーマ定義 (DDL) の場所
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

# Next.js を静的書き出しした結果の置き場。
# ここにファイルがあれば FastAPI が "/" で配信する (本番の単一コンテナ構成)。
# 開発中は存在しないので、その場合は /docs へリダイレクトする。
# 環境変数で差し替えられるようにしてある (Dockerイメージ内の配置に合わせるため)。
FRONTEND_DIR = Path(os.environ.get("FRONTEND_DIR", BASE_DIR / "frontend" / "out"))

# ---------------------------------------------------------------
# データの前提 (分析フェーズで確定した値)
# ---------------------------------------------------------------

# 年度は4月始まり
FISCAL_YEAR_START_MONTH = 4

# Excelから読むシート名
SHEET_CONTRACTS = "レンタル契約データ"
SHEET_PRODUCTS = "商品マスタ"

# ---------------------------------------------------------------
# API
# ---------------------------------------------------------------

# Next.js は別ポートで動くので、ブラウザからのアクセスを許可する必要がある。
# ローカル起動のみを想定しているため localhost だけを許す
CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

# アップロードの上限 (フェーズ6で使う)
UPLOAD_MAX_BYTES = 20 * 1024 * 1024  # 20MB
UPLOAD_ALLOWED_SUFFIX = ".xlsx"  # .xlsm (マクロ付き) は受け付けない
