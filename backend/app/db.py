"""SQLiteへの接続とスキーマ適用。

接続の作り方をここ1か所に集約する。services/ もスクリプトもこの関数を使う。
"""

import sqlite3

import numpy as np

from . import config

# sqlite3 は numpy の数値型 (np.int64 など) をそのままバインドできない。
# pandas から取り出した値をそのまま executemany に渡せるよう、変換規則を登録しておく。
sqlite3.register_adapter(np.int64, int)
sqlite3.register_adapter(np.int32, int)
sqlite3.register_adapter(np.float64, float)


def get_connection(db_path=None):
    """SQLite接続を返す。

    db_path を省略すると config.DB_PATH (data/rental.db) を使う。
    テストでは一時ファイルのパスを渡して差し替える。
    """
    if db_path is None:
        db_path = config.DB_PATH

    # 親ディレクトリが無いと sqlite3.connect が失敗するので先に作る
    db_path.parent.mkdir(parents=True, exist_ok=True)

    # ★check_same_thread=False が必要★
    #
    # FastAPIは同期の依存関係 (get_db) とエンドポイント本体を、
    # スレッドプールの**別々のスレッド**で実行することがある。
    # 既定 (True) だと「接続を作ったスレッド以外から使った」と判断されて
    #   sqlite3.ProgrammingError: SQLite objects created in a thread
    #   can only be used in that same thread
    # で500になる。同時アクセスがあると再現する
    # (逐次アクセスだと同じスレッドが再利用されるので気づきにくい)。
    #
    # 接続はリクエストごとに作って閉じており、1つの接続を複数リクエストで
    # 共有しないため、このチェックを外しても競合は起きない。
    conn = sqlite3.connect(db_path, check_same_thread=False)

    # 行を列名でも参照できるようにする (row["contract_id"] のように書ける)
    conn.row_factory = sqlite3.Row

    # SQLiteは既定で外部キーを検査しない。明示的に有効化する
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


def get_db():
    """FastAPIの依存関係として使う接続。リクエストごとに開いて閉じる。

    SQLiteの接続はスレッドをまたげない。FastAPIの同期エンドポイントは
    スレッドプールで動くため、接続を使い回さずリクエストごとに作る。
    """
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def create_schema(conn):
    """schema.sql を適用してテーブルとインデックスを作る。

    schema.sql は CREATE TABLE IF NOT EXISTS で書いてあるので、
    既にテーブルがある場合は何もしない。
    """
    ddl = config.SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(ddl)
