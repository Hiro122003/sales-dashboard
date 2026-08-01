"""アップロード機能のテスト。正常系と異常系。

**このテストは本番のDB (data/rental.db) を書き換えない。**
取り込みを試すテストでは config.DB_PATH を一時ファイルに差し替える。

検証だけのテストは差し替えなくてよい (validate はDBに触らないため)。
それ自体をテストで確かめている。
"""

from io import BytesIO

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import config, etl
from backend.app.db import create_schema, get_connection
from backend.app.main import app
from backend.app.services import upload as upload_service

# 正しいデータを1つ取り込んだときに出るはずの値
本物の総売上 = 2_009_825_000


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# ---------------------------------------------------------------
# テスト用のExcelを組み立てる
# ---------------------------------------------------------------


def 契約を作る(契約ID, 契約日, 顧客区分, 顧客名, 地域, 期間, ステータス, 配送料, 明細):
    """1契約ぶんの行を作る。

    明細 は (カテゴリ, 商品名, 数量, 月額単価, 取付費単価) のリスト。
    金額は式どおりに計算するので、既定では検算がすべて100%一致する。
    """
    終了日 = pd.Timestamp(契約日) + pd.DateOffset(months=期間)

    行一覧 = []
    明細計の合計 = 0

    for 番号, (カテゴリ, 商品名, 数量, 月額単価, 取付費単価) in enumerate(明細, start=1):
        明細計 = 数量 * 月額単価 * 期間 + 数量 * 取付費単価
        明細計の合計 += 明細計

        行一覧.append(
            {
                "契約ID": 契約ID,
                "契約日": pd.Timestamp(契約日),
                "顧客区分": 顧客区分,
                "顧客名": 顧客名,
                "地域": 地域,
                "レンタル期間(月)": 期間,
                "契約終了日": 終了日,
                "ステータス": ステータス,
                "明細ID": f"{契約ID}-{番号:02d}",
                "商品カテゴリ": カテゴリ,
                "商品名": 商品名,
                "数量": 数量,
                "月額単価": 月額単価,
                "取付費単価": 取付費単価,
                # 配送料は契約の先頭行にだけ入れる (元データと同じ形)
                "配送料": 配送料 if 番号 == 1 else None,
                "明細計": 明細計,
            }
        )

    # 契約金額合計は契約粒度の値を全明細行にコピーする (元データと同じ形)
    契約金額合計 = 明細計の合計 + 配送料
    for 行 in 行一覧:
        行["契約金額合計"] = 契約金額合計

    return 行一覧


def 明細の行を作る():
    """検算がすべて通る小さなデータを作る。"""
    行一覧 = []

    行一覧 += 契約を作る(
        "C-2024-00001", "2024-04-01", "個人", "山田太郎", "東京都", 6, "返却済", 2000,
        [("家具", "ソファ", 2, 4500, 0), ("家電", "冷蔵庫", 1, 3000, 5000)],
    )
    行一覧 += 契約を作る(
        "C-2024-00002", "2024-05-01", "法人", "テスト株式会社", "大阪府", 12, "契約中", 5000,
        [("機材", "プロジェクター", 3, 8000, 2000)],
    )
    行一覧 += 契約を作る(
        "C-2025-00003", "2025-04-01", "個人", "佐藤花子", "福岡県", 3, "延長", 1500,
        [("家電", "洗濯機", 1, 2500, 3000)],
    )

    return 行一覧


def 商品マスタの行を作る():
    return [
        {"商品カテゴリ": "家具", "商品名": "ソファ", "月額(下限)": 4000, "月額(上限)": 5000,
         "取付費(下限)": 0, "取付費(上限)": 0},
        {"商品カテゴリ": "家電", "商品名": "冷蔵庫", "月額(下限)": 2500, "月額(上限)": 3500,
         "取付費(下限)": 4000, "取付費(上限)": 6000},
        {"商品カテゴリ": "家電", "商品名": "洗濯機", "月額(下限)": 2000, "月額(上限)": 3000,
         "取付費(下限)": 2000, "取付費(上限)": 4000},
        {"商品カテゴリ": "機材", "商品名": "プロジェクター", "月額(下限)": 7000, "月額(上限)": 9000,
         "取付費(下限)": 1000, "取付費(上限)": 3000},
    ]


def Excelを組み立てる(明細の行=None, マスタの行=None, 契約シート名=None, マスタシート名=None):
    """DataFrameからxlsxのバイト列を作る。"""
    if 明細の行 is None:
        明細の行 = 明細の行を作る()
    if マスタの行 is None:
        マスタの行 = 商品マスタの行を作る()
    if 契約シート名 is None:
        契約シート名 = config.SHEET_CONTRACTS
    if マスタシート名 is None:
        マスタシート名 = config.SHEET_PRODUCTS

    明細df = pd.DataFrame(明細の行)
    マスタdf = pd.DataFrame(マスタの行)

    書き出し先 = BytesIO()
    with pd.ExcelWriter(書き出し先, engine="openpyxl") as writer:
        明細df.to_excel(writer, sheet_name=契約シート名, index=False)
        マスタdf.to_excel(writer, sheet_name=マスタシート名, index=False)

    return 書き出し先.getvalue()


@pytest.fixture(scope="module")
def 正しいExcel():
    return Excelを組み立てる()


def 検証項目を引く(レポート, 名前):
    for 項目 in レポート["checks"]:
        if 項目["name"] == 名前:
            return 項目
    return None


# ===============================================================
# 1. 検証 — 正常系
# ===============================================================


def test_正しいファイルは検証を通る(正しいExcel):
    レポート = upload_service.validate(正しいExcel, "test.xlsx")

    assert レポート["ok"] is True
    assert レポート["errors"] == []
    assert レポート["warnings"] == []

    for 項目 in レポート["checks"]:
        assert 項目["status"] == upload_service.OK, 項目


def test_検証レポートに要約が入る(正しいExcel):
    レポート = upload_service.validate(正しいExcel, "test.xlsx")
    要約 = レポート["summary"]

    assert 要約["contract_count"] == 3
    assert 要約["item_count"] == 4
    assert 要約["customer_count"] == 3
    assert 要約["period_from"] == "2024-04-01"
    assert 要約["period_to"] == "2025-04-01"

    # 総売上 = 明細計 + 配送料
    assert 要約["total_revenue"] == 要約["line_total"] + 要約["shipping_fee"]
    assert 要約["shipping_fee"] == 2000 + 5000 + 1500

    # 按分の行数は契約期間の合計
    assert 要約["monthly_rows"] == 6 + 12 + 3


def test_本物のExcelも検証を通る():
    """付属のExcelをアップロードしても通ること。"""
    if not config.EXCEL_PATH.exists():
        pytest.skip("元のExcelがありません")

    中身 = config.EXCEL_PATH.read_bytes()
    レポート = upload_service.validate(中身, "レンタル売上データ.xlsx")

    assert レポート["ok"] is True
    assert レポート["warnings"] == []
    assert レポート["summary"]["total_revenue"] == 本物の総売上


def test_検証はDBに触らない(正しいExcel):
    """★validate は読むことすらしない★

    小さなテストデータで検証しても、本番DBの数字が変わらないこと。
    """
    conn = get_connection(config.DB_PATH)
    try:
        前 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
        前の履歴 = conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0]
    finally:
        conn.close()

    upload_service.validate(正しいExcel, "test.xlsx")

    conn = get_connection(config.DB_PATH)
    try:
        後 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
        後の履歴 = conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0]
    finally:
        conn.close()

    assert 前 == 後
    assert 前の履歴 == 後の履歴


# ===============================================================
# 2. 検証 — 拒否する異常系 (構造の問題)
# ===============================================================


def test_マクロ付きファイルは拒否する(正しいExcel):
    レポート = upload_service.validate(正しいExcel, "データ.xlsm")

    assert レポート["ok"] is False
    assert ".xlsm" in レポート["errors"][0]


def test_拡張子が違うと拒否する(正しいExcel):
    レポート = upload_service.validate(正しいExcel, "データ.csv")

    assert レポート["ok"] is False
    assert ".xlsx" in レポート["errors"][0]


def test_空のファイルは拒否する():
    レポート = upload_service.validate(b"", "空.xlsx")

    assert レポート["ok"] is False
    assert "空" in レポート["errors"][0]


def test_サイズ超過は拒否する(monkeypatch, 正しいExcel):
    # 上限を小さくして超過させる
    monkeypatch.setattr(config, "UPLOAD_MAX_BYTES", 100)

    レポート = upload_service.validate(正しいExcel, "大きい.xlsx")

    assert レポート["ok"] is False
    assert "上限" in レポート["errors"][0]


def test_Excelでないファイルは拒否する():
    レポート = upload_service.validate(b"this is not an excel file", "にせもの.xlsx")

    assert レポート["ok"] is False
    assert len(レポート["errors"]) == 1


def test_シートが足りないと拒否する():
    中身 = Excelを組み立てる(契約シート名="ちがう名前")
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is False
    assert config.SHEET_CONTRACTS in レポート["errors"][0]

    項目 = 検証項目を引く(レポート, "シート構成")
    assert 項目["status"] == upload_service.ERROR


def test_必須列が足りないと拒否する():
    行一覧 = 明細の行を作る()
    for 行 in 行一覧:
        del 行["配送料"]

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is False
    assert "配送料" in レポート["errors"][0]


def test_日付が読めないと拒否する():
    行一覧 = 明細の行を作る()
    行一覧[0]["契約日"] = "日付ではない文字列"

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is False
    assert "契約日" in レポート["errors"][0]


def test_数値が読めないと拒否する():
    行一覧 = 明細の行を作る()
    行一覧[0]["数量"] = "たくさん"

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is False
    assert "数量" in レポート["errors"][0]


def test_明細IDが重複すると拒否する():
    行一覧 = 明細の行を作る()
    行一覧[1]["明細ID"] = 行一覧[0]["明細ID"]

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is False
    assert "明細ID" in レポート["errors"][0]


# ===============================================================
# 3. 検証 — 警告する異常系 (内容の問題)
#
# 料金体系が変わることはあり得るので、内容の問題では取り込みを止めない。
# ===============================================================


def test_金額式が合わないと警告するが取り込みは許す():
    行一覧 = 明細の行を作る()
    # 明細計だけを書き換えて式と合わなくする
    行一覧[0]["明細計"] = 行一覧[0]["明細計"] + 100

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    # ★拒否ではなく警告★
    assert レポート["ok"] is True
    assert len(レポート["warnings"]) > 0

    項目 = 検証項目を引く(レポート, "金額式の検算")
    assert 項目["status"] == upload_service.WARNING
    assert "75.00%" in 項目["message"]  # 4明細のうち3件が一致


def test_契約金額合計が合わないと警告する():
    行一覧 = 明細の行を作る()
    for 行 in 行一覧:
        if 行["契約ID"] == "C-2024-00001":
            行["契約金額合計"] = 1

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is True

    項目 = 検証項目を引く(レポート, "契約金額の検算")
    assert 項目["status"] == upload_service.WARNING


def test_マスタにない商品は警告する():
    行一覧 = 明細の行を作る()
    行一覧[0]["商品名"] = "モニタースタンド"

    中身 = Excelを組み立てる(明細の行=行一覧)
    レポート = upload_service.validate(中身, "test.xlsx")

    assert レポート["ok"] is True

    項目 = 検証項目を引く(レポート, "商品マスタとの整合")
    assert 項目["status"] == upload_service.WARNING
    assert "モニタースタンド" in 項目["message"]


# ===============================================================
# 4. 取り込み — 一時DBを使う
# ===============================================================


@pytest.fixture
def 一時DB(tmp_path, monkeypatch):
    """本番DBを触らないよう、パスを一時ファイルに差し替える。"""
    db = tmp_path / "rental_test.db"
    backup = tmp_path / "backup"
    cache = tmp_path / "cache" / "report.pptx"

    monkeypatch.setattr(config, "DB_PATH", db)
    monkeypatch.setattr(config, "BACKUP_DIR", backup)
    monkeypatch.setattr(config, "REPORT_CACHE_PATH", cache)

    return db


def test_取り込むとデータが入る(一時DB, 正しいExcel):
    結果 = upload_service.commit(正しいExcel, "test.xlsx")

    assert 結果["success"] is True

    conn = get_connection(一時DB)
    try:
        契約数 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
        明細数 = conn.execute("SELECT COUNT(*) FROM contract_items").fetchone()[0]
        按分数 = conn.execute("SELECT COUNT(*) FROM monthly_revenue").fetchone()[0]
        総売上 = conn.execute(
            """
            SELECT (SELECT SUM(line_total) FROM contract_items)
                 + (SELECT SUM(shipping_fee) FROM contracts)
            """
        ).fetchone()[0]
        按分合計 = conn.execute("SELECT SUM(recognized_amount) FROM monthly_revenue").fetchone()[0]
    finally:
        conn.close()

    assert 契約数 == 3
    assert 明細数 == 4
    assert 按分数 == 6 + 12 + 3
    assert 総売上 == 結果["report"]["summary"]["total_revenue"]
    # 按分の合計が1円も違わないこと
    assert 按分合計 == 総売上


def test_取り込みが履歴に残る(一時DB, 正しいExcel):
    upload_service.commit(正しいExcel, "test.xlsx")

    conn = get_connection(一時DB)
    try:
        行 = conn.execute(
            "SELECT filename, status, item_count, total_revenue FROM upload_history"
        ).fetchone()
    finally:
        conn.close()

    assert 行["filename"] == "test.xlsx"
    assert 行["status"] == "success"
    assert 行["item_count"] == 4


def test_初回はバックアップを取らない(一時DB, 正しいExcel):
    """DBがまだ無いときはバックアップするものが無い。"""
    結果 = upload_service.commit(正しいExcel, "test.xlsx")

    assert 結果["backup_path"] is None


def test_2回目はバックアップを取る(一時DB, 正しいExcel):
    upload_service.commit(正しいExcel, "1回目.xlsx")
    結果 = upload_service.commit(正しいExcel, "2回目.xlsx")

    assert 結果["success"] is True
    assert 結果["backup_path"] is not None

    from pathlib import Path

    バックアップ = Path(結果["backup_path"])
    assert バックアップ.exists()
    assert バックアップ.name.startswith("rental_")
    assert バックアップ.suffix == ".db"


def test_全置換になる(一時DB, 正しいExcel):
    """★追記ではなく置き換え★ 前のデータが残らないこと。"""
    upload_service.commit(正しいExcel, "1回目.xlsx")

    # 契約を1件だけにしたファイルを入れ直す
    行一覧 = 契約を作る(
        "C-2026-00099", "2026-01-01", "個人", "新規太郎", "北海道", 1, "返却済", 800,
        [("家具", "ソファ", 1, 4000, 0)],
    )
    小さいExcel = Excelを組み立てる(明細の行=行一覧)

    結果 = upload_service.commit(小さいExcel, "2回目.xlsx")
    assert 結果["success"] is True

    conn = get_connection(一時DB)
    try:
        契約数 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
        契約ID一覧 = conn.execute("SELECT contract_id FROM contracts").fetchall()
        履歴数 = conn.execute("SELECT COUNT(*) FROM upload_history").fetchone()[0]
    finally:
        conn.close()

    assert 契約数 == 1
    assert 契約ID一覧[0]["contract_id"] == "C-2026-00099"
    # 履歴は置き換えずに積み上がる
    assert 履歴数 == 2


def test_検証に落ちるファイルは取り込まない(一時DB, 正しいExcel):
    """先に正しいデータを入れておき、壊れたファイルで上書きされないことを見る。"""
    upload_service.commit(正しいExcel, "正しい.xlsx")

    結果 = upload_service.commit(b"not an excel", "こわれ.xlsx")

    assert 結果["success"] is False
    assert 結果["report"]["ok"] is False

    conn = get_connection(一時DB)
    try:
        契約数 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
    finally:
        conn.close()

    # 既存データが残っていること
    assert 契約数 == 3


def test_取り込み中に検算が合わなければ元に戻す(一時DB, 正しいExcel, monkeypatch):
    """★ロールバックの確認★

    書き込んだあとの検算でずれを見つけたら、確定せずに元のデータを保持する。
    """
    upload_service.commit(正しいExcel, "正しい.xlsx")

    # 別の中身のファイルを用意する (入れ替わってしまったら分かるように)
    行一覧 = 契約を作る(
        "C-2026-00099", "2026-01-01", "個人", "新規太郎", "北海道", 1, "返却済", 800,
        [("家具", "ソファ", 1, 4000, 0)],
    )
    別のExcel = Excelを組み立てる(明細の行=行一覧)

    # 確定前の検算がずれを報告するようにする
    def わざとずれを返す(conn, 期待する総売上):
        return "テスト用に検算を失敗させました"

    monkeypatch.setattr(upload_service, "_DBの数字を検算する", わざとずれを返す)

    結果 = upload_service.commit(別のExcel, "失敗する.xlsx")

    assert 結果["success"] is False
    assert "元のデータを保持" in 結果["message"]

    conn = get_connection(一時DB)
    try:
        契約ID一覧 = conn.execute("SELECT contract_id FROM contracts ORDER BY contract_id").fetchall()
        履歴 = conn.execute(
            "SELECT filename, status FROM upload_history ORDER BY id DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()

    # 元の3契約がそのまま残っていること
    assert len(契約ID一覧) == 3
    assert 契約ID一覧[0]["contract_id"] == "C-2024-00001"

    # 失敗も履歴に残ること
    assert 履歴["filename"] == "失敗する.xlsx"
    assert 履歴["status"] == "failed"


def test_取り込むとレポートのキャッシュを捨てる(一時DB, 正しいExcel):
    """古いレポートが配られないようにする。"""
    config.REPORT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.REPORT_CACHE_PATH.write_bytes("古いレポート".encode("utf-8"))

    assert config.REPORT_CACHE_PATH.exists()

    upload_service.commit(正しいExcel, "test.xlsx")

    assert not config.REPORT_CACHE_PATH.exists()


def test_取り込んだあと集計が正しく動く(一時DB, 正しいExcel):
    """取り込み直後のDBを services で集計できること。"""
    from backend.app.filters import Filters
    from backend.app.services import revenue as revenue_service

    upload_service.commit(正しいExcel, "test.xlsx")

    conn = get_connection(一時DB)
    try:
        合計 = revenue_service.get_total_revenue(conn, Filters())
        月次 = revenue_service.get_monthly_revenue(conn, Filters(), basis="accrual")
    finally:
        conn.close()

    assert 合計["契約数"] == 3

    按分の合計 = 0
    for 行 in 月次:
        按分の合計 += 行["revenue"]

    assert 按分の合計 == 合計["総売上"]


# ===============================================================
# 5. API — 2段階の流れ
# ===============================================================


def test_validateエンドポイント(client, 正しいExcel):
    応答 = client.post(
        "/api/upload/validate",
        files={"file": ("test.xlsx", 正しいExcel, "application/vnd.ms-excel")},
    )

    assert 応答.status_code == 200
    データ = 応答.json()
    assert データ["ok"] is True
    assert データ["summary"]["contract_count"] == 3
    assert len(データ["checks"]) == 7


def test_validateエンドポイントは拒否も返す(client, 正しいExcel):
    """拒否はHTTPエラーではなく ok=false で返す。

    画面が検証レポートを表示できるようにするため。
    """
    応答 = client.post(
        "/api/upload/validate",
        files={"file": ("データ.xlsm", 正しいExcel, "application/vnd.ms-excel")},
    )

    assert 応答.status_code == 200
    assert 応答.json()["ok"] is False
    assert len(応答.json()["errors"]) == 1


def test_commitエンドポイント(client, 正しいExcel, 一時DB):
    応答 = client.post(
        "/api/upload/commit",
        files={"file": ("test.xlsx", 正しいExcel, "application/vnd.ms-excel")},
    )

    assert 応答.status_code == 200
    データ = 応答.json()
    assert データ["success"] is True
    assert データ["report"]["summary"]["contract_count"] == 3


def test_commitエンドポイントは検証に落ちたら取り込まない(client, 一時DB):
    応答 = client.post(
        "/api/upload/commit",
        files={"file": ("こわれ.xlsx", b"not an excel", "application/vnd.ms-excel")},
    )

    assert 応答.status_code == 200
    assert 応答.json()["success"] is False
    # DBファイルが作られていないこと
    assert not 一時DB.exists()


def test_大きすぎるファイルは413(client, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_MAX_BYTES", 1024)

    大きい中身 = b"x" * 5000
    応答 = client.post(
        "/api/upload/commit",
        files={"file": ("大きい.xlsx", 大きい中身, "application/vnd.ms-excel")},
    )

    assert 応答.status_code == 413


def test_履歴エンドポイント(client):
    応答 = client.get("/api/upload/history")

    assert 応答.status_code == 200
    履歴 = 応答.json()
    assert len(履歴) > 0
    assert 履歴[0]["status"] in ("success", "failed")


def test_検証せずに取り込むエンドポイントが無い(client):
    """★2段階を崩さないための確認★

    /api/upload/ 配下に validate と commit と history 以外が生えていないこと。
    """
    パス一覧 = client.get("/openapi.json").json()["paths"]

    アップロード関連 = []
    for パス in パス一覧:
        if パス.startswith("/api/upload"):
            アップロード関連.append(パス)

    assert sorted(アップロード関連) == [
        "/api/upload/commit",
        "/api/upload/history",
        "/api/upload/validate",
    ]
