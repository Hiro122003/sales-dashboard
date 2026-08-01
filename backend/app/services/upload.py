"""Excelアップロードの検証と取り込み。

**必ず2段階にする。**

    validate() … 検証だけ。DBには一切触らない
    commit()   … 取り込む。失敗したら元のデータを保持する

検証せずに取り込む関数を作らないこと。
ユーザーが検証レポートを見て確認してから取り込む流れを崩さない。

**検証は etl.py の検算をそのまま使う。** 検証用に別実装を書かない。
01の検算が、そのままアップロードのバリデーションになっている。

拒否と警告の分け方:
    構造の問題 (拡張子・シート・列・型)            → 拒否。取り込ませない
    データ内容の問題 (検算の不一致・マスタ未登録)   → 警告。判断はユーザーに委ねる

新しいデータで料金体系が変わることはあり得るので、内容の問題では止めない。
"""

import json
import shutil
from datetime import datetime
from io import BytesIO

from .. import config, etl
from ..db import create_schema, get_connection

# 検証項目の状態
OK = "ok"
WARNING = "warning"
ERROR = "error"


class 取り込み失敗(Exception):
    """取り込みの途中で問題が起きたことを表す。トランザクションを戻すために使う。"""


def _検証項目(名前, 状態, メッセージ):
    return {"name": 名前, "status": 状態, "message": メッセージ}


# ---------------------------------------------------------------
# 検証 (DBには一切触らない)
# ---------------------------------------------------------------


def validate(ファイルの中身, ファイル名):
    """アップロードされたExcelを検証してレポートを返す。

    **この関数はDBを読み書きしない。** 受け取った中身だけで完結する。

    戻り値の ok が False なら取り込めない (構造の問題がある)。
    True でも warnings が入っていることがある (内容の問題)。
    """
    レポート = {
        "ok": False,
        "filename": ファイル名,
        "file_size": len(ファイルの中身),
        "checks": [],
        "warnings": [],
        "errors": [],
        "summary": None,
    }

    # --- 検証1: 拡張子とサイズ ---
    問題 = _ファイルの形式を調べる(ファイルの中身, ファイル名)
    if 問題:
        レポート["checks"].append(_検証項目("ファイル形式", ERROR, 問題))
        レポート["errors"].append(問題)
        return レポート

    サイズの表示 = f"{len(ファイルの中身) / 1024 / 1024:.1f}MB"
    レポート["checks"].append(
        _検証項目("ファイル形式", OK, f"{ファイル名} / {サイズの表示}")
    )

    # --- 検証2〜4: シート・列・型 (構造の問題は拒否) ---
    try:
        契約明細, 商品マスタ = etl.read_excel(BytesIO(ファイルの中身))
    except etl.構造エラー as エラー:
        レポート["checks"].append(_検証項目("シート構成", ERROR, str(エラー)))
        レポート["errors"].append(str(エラー))
        return レポート
    except Exception as エラー:
        # openpyxl が読めない壊れたファイルなど
        メッセージ = f"Excelとして読み込めませんでした: {エラー}"
        レポート["checks"].append(_検証項目("シート構成", ERROR, メッセージ))
        レポート["errors"].append(メッセージ)
        return レポート

    レポート["checks"].append(
        _検証項目(
            "シート構成",
            OK,
            f"{config.SHEET_CONTRACTS} / {config.SHEET_PRODUCTS}",
        )
    )

    try:
        etl.validate_structure(契約明細, 商品マスタ)
    except etl.構造エラー as エラー:
        レポート["checks"].append(_検証項目("必須列・型変換", ERROR, str(エラー)))
        レポート["errors"].append(str(エラー))
        return レポート

    レポート["checks"].append(
        _検証項目(
            "必須列・型変換",
            OK,
            f"{len(etl.REQUIRED_CONTRACT_COLUMNS)}列すべて存在。日付・数値も変換できます",
        )
    )

    # --- ここから内容の検証。問題があっても警告にとどめる ---
    tables = etl.build_all(契約明細, 商品マスタ)
    検算 = etl.check_amounts(契約明細, 商品マスタ, tables)

    # 検証5: 明細計の式
    明細計の一致率 = 検算["明細計の一致率"]
    if 明細計の一致率 == 100.0:
        レポート["checks"].append(
            _検証項目("金額式の検算", OK, f"一致率 {明細計の一致率:.2f}%")
        )
    else:
        メッセージ = (
            f"一致率 {明細計の一致率:.2f}% "
            f"({検算['明細計の一致件数']:,}/{検算['明細数']:,})。"
            "料金体系が変わった可能性があります"
        )
        レポート["checks"].append(_検証項目("金額式の検算", WARNING, メッセージ))
        レポート["warnings"].append(f"明細計の式が合わない明細があります ({明細計の一致率:.2f}%)")

    # 検証6: 契約金額合計の検算
    契約金額の一致率 = 検算["契約金額の一致率"]
    if 契約金額の一致率 == 100.0:
        レポート["checks"].append(
            _検証項目("契約金額の検算", OK, f"一致率 {契約金額の一致率:.2f}%")
        )
    else:
        メッセージ = f"一致率 {契約金額の一致率:.2f}% ({検算['契約金額の一致件数']:,}/{検算['契約数']:,})"
        レポート["checks"].append(_検証項目("契約金額の検算", WARNING, メッセージ))
        レポート["warnings"].append(f"契約金額合計が合わない契約があります ({契約金額の一致率:.2f}%)")

    # 検証7: 按分の合計
    if 検算["按分と総売上が一致"]:
        レポート["checks"].append(
            _検証項目(
                "按分合計の一致",
                OK,
                f"{検算['按分合計']:,}円 ({検算['按分の行数']:,}行)",
            )
        )
    else:
        差 = 検算["按分合計"] - 検算["総売上"]
        メッセージ = f"按分の合計が総売上と {差:+,}円ずれています"
        レポート["checks"].append(_検証項目("按分合計の一致", WARNING, メッセージ))
        レポート["warnings"].append(メッセージ)

    # 検証8: 商品マスタとの整合
    マスタ未登録 = 検算["マスタ未登録の商品"]
    if マスタ未登録:
        商品名の一覧 = []
        for カテゴリ, 商品名 in マスタ未登録:
            商品名の一覧.append(f"{カテゴリ}/{商品名}")

        メッセージ = f"マスタにない商品: {', '.join(商品名の一覧)}"
        レポート["checks"].append(_検証項目("商品マスタとの整合", WARNING, メッセージ))
        レポート["warnings"].append(メッセージ)
    else:
        レポート["checks"].append(
            _検証項目("商品マスタとの整合", OK, "マスタにない商品はありません")
        )

    # --- 変換したテーブル同士の整合。ここが崩れるのは取り込んではいけない ---
    整合の問題 = etl.check_tables_consistency(tables)
    if 整合の問題:
        for 問題 in 整合の問題:
            レポート["checks"].append(_検証項目("テーブルの整合", ERROR, 問題))
            レポート["errors"].append(問題)
        return レポート

    # --- 読み込み内容の要約 ---
    レポート["summary"] = {
        "item_count": 検算["明細数"],
        "contract_count": 検算["契約数"],
        "customer_count": 検算["顧客数"],
        "total_revenue": 検算["総売上"],
        "line_total": 検算["明細計合計"],
        "shipping_fee": 検算["配送料合計"],
        "monthly_rows": 検算["按分の行数"],
        "period_from": 検算["期間開始"],
        "period_to": 検算["期間終了"],
    }

    レポート["ok"] = True
    return レポート


def _ファイルの形式を調べる(ファイルの中身, ファイル名):
    """拡張子とサイズを調べる。問題があればメッセージを返す。"""
    名前 = (ファイル名 or "").lower()

    # .xlsm (マクロ付き) は受け付けない
    if 名前.endswith(".xlsm"):
        return "マクロ付きファイル (.xlsm) は受け付けません。.xlsx で保存し直してください"

    if not 名前.endswith(config.UPLOAD_ALLOWED_SUFFIX):
        return f"{config.UPLOAD_ALLOWED_SUFFIX} ファイルを指定してください (受け取った名前: {ファイル名})"

    if len(ファイルの中身) == 0:
        return "ファイルが空です"

    if len(ファイルの中身) > config.UPLOAD_MAX_BYTES:
        上限 = config.UPLOAD_MAX_BYTES / 1024 / 1024
        実際 = len(ファイルの中身) / 1024 / 1024
        return f"サイズが上限を超えています ({実際:.1f}MB / 上限 {上限:.0f}MB)"

    return None


# ---------------------------------------------------------------
# 取り込み
# ---------------------------------------------------------------


def commit(ファイルの中身, ファイル名, db_path=None):
    """検証を通してから取り込む。全置換 + バックアップ。

    手順:
        1. 検証する (拒否があれば何もしない)
        2. 既存DBを data/backup/ に退避する
        3. トランザクションの中で全テーブルを入れ替える
        4. **コミット前に**DBから数字を読み直して検算する
        5. 合わなければ例外を投げてロールバックする
        6. upload_history に記録する
        7. レポートのキャッシュを捨てる

    設計書は一時テーブル (_staging_*) を経由する案だったが、
    SQLiteでは DELETE + INSERT がトランザクションの中で完結し、
    コミット前に同じ接続から新しい値を読める。
    そのため一時テーブルを作らずに「投入 → 検証 → 確定」が実現できる。
    """
    if db_path is None:
        db_path = config.DB_PATH

    # --- 1. 検証 ---
    レポート = validate(ファイルの中身, ファイル名)

    if not レポート["ok"]:
        return {
            "success": False,
            "message": "検証に通らなかったため取り込みませんでした",
            "report": レポート,
            "backup_path": None,
        }

    # --- 2. バックアップ ---
    バックアップ先 = _バックアップを取る(db_path)

    # 検証で作ったのと同じ変換をもう一度通す
    契約明細, 商品マスタ = etl.read_excel(BytesIO(ファイルの中身))
    tables = etl.build_all(契約明細, 商品マスタ)

    期待する総売上 = レポート["summary"]["total_revenue"]

    conn = get_connection(db_path)
    try:
        create_schema(conn)

        try:
            # --- 3〜5. 入れ替えて、確定する前に検算する ---
            with conn:
                etl.replace_tables(conn, tables)

                ずれ = _DBの数字を検算する(conn, 期待する総売上)
                if ずれ:
                    # with conn: の中で例外を投げるとロールバックされる。
                    # 既存のデータはそのまま残る
                    raise 取り込み失敗(ずれ)

                # --- 6. 履歴に記録する (同じトランザクションの中で) ---
                _履歴に記録する(
                    conn,
                    ファイル名=ファイル名,
                    ファイルサイズ=len(ファイルの中身),
                    要約=レポート["summary"],
                    状態="success",
                    メッセージ=レポート["warnings"],
                    バックアップ先=バックアップ先,
                )

            conn.execute("ANALYZE")
            conn.commit()

        except Exception as エラー:
            # ロールバック済み。失敗したことを履歴に残す
            _履歴に記録する(
                conn,
                ファイル名=ファイル名,
                ファイルサイズ=len(ファイルの中身),
                要約=レポート["summary"],
                状態="failed",
                メッセージ=[str(エラー)],
                バックアップ先=バックアップ先,
            )
            conn.commit()

            return {
                "success": False,
                "message": f"取り込みに失敗したため元のデータを保持しました: {エラー}",
                "report": レポート,
                "backup_path": str(バックアップ先) if バックアップ先 else None,
            }
    finally:
        conn.close()

    # --- 7. レポートのキャッシュを捨てる ---
    _レポートのキャッシュを捨てる()

    return {
        "success": True,
        "message": "取り込みました",
        "report": レポート,
        "backup_path": str(バックアップ先) if バックアップ先 else None,
    }


def _バックアップを取る(db_path):
    """既存DBを data/backup/rental_YYYYMMDD_HHMMSS.db に退避する。

    DBがまだ無ければ何もしない (初回アップロード)。
    """
    if not db_path.exists():
        return None

    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    日時 = datetime.now().strftime("%Y%m%d_%H%M%S")
    退避先 = config.BACKUP_DIR / f"rental_{日時}.db"

    shutil.copy2(db_path, 退避先)

    return 退避先


def _DBの数字を検算する(conn, 期待する総売上):
    """書き込んだ直後のDBから数字を読み直して確かめる。

    まだコミットしていないが、同じ接続からは新しい値が見える。
    問題があればメッセージを返す (無ければ None)。
    """
    総売上 = conn.execute(
        """
        SELECT (SELECT SUM(line_total) FROM contract_items)
             + (SELECT SUM(shipping_fee) FROM contracts)
        """
    ).fetchone()[0]

    if 総売上 != 期待する総売上:
        return f"DBの総売上がExcelの検算値と違います (DB {総売上:,} / 期待 {期待する総売上:,})"

    按分合計 = conn.execute("SELECT SUM(recognized_amount) FROM monthly_revenue").fetchone()[0]
    if 按分合計 != 総売上:
        return f"按分の合計が総売上と一致しません (按分 {按分合計:,} / 総売上 {総売上:,})"

    return None


def _履歴に記録する(conn, ファイル名, ファイルサイズ, 要約, 状態, メッセージ, バックアップ先):
    """upload_history に1行足す。成功でも失敗でも必ず記録する。"""
    if 要約 is None:
        要約 = {}

    conn.execute(
        """
        INSERT INTO upload_history
            (filename, uploaded_at, file_size, item_count,
             contract_count, total_revenue, status, message, backup_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ファイル名,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            ファイルサイズ,
            要約.get("item_count"),
            要約.get("contract_count"),
            要約.get("total_revenue"),
            状態,
            json.dumps(メッセージ, ensure_ascii=False),
            str(バックアップ先) if バックアップ先 else None,
        ),
    )


def _レポートのキャッシュを捨てる():
    """PowerPointレポートのキャッシュを消す (フェーズ7で作るもの)。

    データが変わったのに古いレポートが配られるのを防ぐ。
    まだ無ければ何もしない。
    """
    if config.REPORT_CACHE_PATH.exists():
        config.REPORT_CACHE_PATH.unlink()
