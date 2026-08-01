"""フィルタの選択肢と、データの最終更新日時。

画面のヘッダーとフィルタバーが使う。集計ではないが、
DBの中身から作る点は同じなので services/ に置く。
"""

from .base import rows_to_dicts


def get_filter_options(conn):
    """フィルタの選択肢一覧を返す。

    値をコードに直書きせず、DBに実際に入っているものから作る。
    データが差し替わったら選択肢も自動で追従する。
    """
    def 一列だけ取る(sql):
        値一覧 = []
        for 行 in conn.execute(sql).fetchall():
            値一覧.append(行[0])
        return 値一覧

    期間 = conn.execute(
        """
        SELECT MIN(substr(contract_date, 1, 7)) AS 開始,
               MAX(substr(contract_date, 1, 7)) AS 終了
        FROM contracts
        """
    ).fetchone()

    按分の期間 = conn.execute(
        "SELECT MIN(month) AS 開始, MAX(month) AS 終了 FROM monthly_revenue"
    ).fetchone()

    return {
        "customer_type": 一列だけ取る("SELECT DISTINCT customer_type FROM contracts ORDER BY customer_type"),
        "category": 一列だけ取る("SELECT DISTINCT category FROM contract_items ORDER BY category"),
        "region": 一列だけ取る("SELECT DISTINCT region FROM contracts ORDER BY region"),
        "rental_months": 一列だけ取る("SELECT DISTINCT rental_months FROM contracts ORDER BY rental_months"),
        "status": 一列だけ取る("SELECT DISTINCT status FROM contracts ORDER BY status"),
        # 契約日の範囲。契約ベースで見るときの期間スライダーの端になる
        "date_min": 期間["開始"],
        "date_max": 期間["終了"],
        # 按分は契約期間ぶん先まで伸びる。按分ベースで見るときはこちらが端になる
        "accrual_month_min": 按分の期間["開始"],
        "accrual_month_max": 按分の期間["終了"],
    }


def get_last_updated(conn):
    """データの最終更新日時。全画面のヘッダーに出す。

    upload_history の最新の成功レコードを見る。1件も無ければ None。
    """
    行 = conn.execute(
        """
        SELECT filename, uploaded_at, item_count, contract_count, total_revenue
        FROM upload_history
        WHERE status = 'success'
        ORDER BY uploaded_at DESC, id DESC
        LIMIT 1
        """
    ).fetchone()

    if 行 is None:
        return None
    return dict(行)


def get_upload_history(conn, limit=20):
    """アップロード履歴。/upload 画面で使う。"""
    sql = """
        SELECT id, filename, uploaded_at, file_size, item_count,
               contract_count, total_revenue, status, message, backup_path
        FROM upload_history
        ORDER BY id DESC
        LIMIT ?
    """
    return rows_to_dicts(conn.execute(sql, [limit]))
