"""Excel → SQLite の初回投入 (CLI)。

    .\\.venv\\Scripts\\python backend\\scripts\\load_excel.py

処理の流れ:
    1. Excelを読む
    2. 構造の検証 (列・型・重複)      … 問題があれば中止
    3. 4テーブルを組み立てる
    4. 検算 (金額式・按分合計・マスタ整合)
    5. 組み立てたテーブル同士の整合を確認  … 問題があれば中止 (DBに書かない)
    6. SQLiteに書き込む
    7. upload_history に記録する

検証をすべて通ってから書き込むので、途中で止まった場合はDBに何も入らない。
"""

import sys
from datetime import datetime
from pathlib import Path

# `python backend/scripts/load_excel.py` の形で実行できるよう、
# プロジェクト直下を import の探索パスに入れる
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import config, etl  # noqa: E402
from backend.app.db import create_schema, get_connection  # noqa: E402

# ---------------------------------------------------------------
# 既知の正解値 (notebooks/01・02 で確定。.claude/skills/check-aggregation と同じ値)
#
# 付属の「レンタル売上データ.xlsx」を読んだときに出るはずの値。
# 別のExcelを読むと当然ちがう値になるので、ここは「中止」ではなく「警告」にする。
# ---------------------------------------------------------------
既知の正解値 = {
    "明細数": 26_531,
    "契約数": 8_182,
    "顧客数": 325,
    "総売上": 2_009_825_000,
    "明細計合計": 1_978_407_900,
    "配送料合計": 31_417_100,
    "按分の行数": 83_335,
    "粒度ミス時の値": 8_438_058_800,
}


def 円(金額):
    return f"{金額:,}円"


def 見出しを出す(文字列):
    print()
    print("=" * 62)
    print(文字列)
    print("=" * 62)


def 検算レポートを出す(結果):
    """検算の結果を人が読める形で出す。"""
    見出しを出す("検算")

    # --- 金額式 ---
    一致率 = 結果["明細計の一致率"]
    印 = "OK  " if 一致率 == 100.0 else "警告"
    print(f"[{印}] 明細計の式          一致率 {一致率:.2f}%  ({結果['明細計の一致件数']:,}/{結果['明細数']:,})")
    print("       明細計 = 数量×月額単価×期間 + 数量×取付費単価")

    契約一致率 = 結果["契約金額の一致率"]
    印 = "OK  " if 契約一致率 == 100.0 else "警告"
    print(f"[{印}] 契約金額の式        一致率 {契約一致率:.2f}%  ({結果['契約金額の一致件数']:,}/{結果['契約数']:,})")
    print("       契約金額合計 = Σ明細計 + 配送料")

    # --- 按分 ---
    印 = "OK  " if 結果["按分と総売上が一致"] else "NG  "
    print(f"[{印}] 按分合計と総売上    {円(結果['按分合計'])}  ({結果['按分の行数']:,}行)")

    # --- マスタ整合 ---
    マスタ未登録 = 結果["マスタ未登録の商品"]
    if マスタ未登録:
        print(f"[警告] 商品マスタとの整合  マスタに無い商品が {len(マスタ未登録)}件")
        for カテゴリ, 商品名 in マスタ未登録:
            print(f"       - {カテゴリ} / {商品名}")
    else:
        print("[OK  ] 商品マスタとの整合  マスタに無い商品は無し")

    # --- 売上の内訳 ---
    見出しを出す("売上")
    print(f"  明細計の合計 : {円(結果['明細計合計']):>20}")
    print(f"  配送料の合計 : {円(結果['配送料合計']):>20}")
    print(f"  {'-' * 36}")
    print(f"  総売上       : {円(結果['総売上']):>20}")
    print()
    print(f"  (参考) 明細粒度のまま契約金額合計を足した場合: {円(結果['粒度ミス時の値'])}")
    倍率 = 結果["粒度ミス時の値"] / 結果["総売上"]
    print(f"         正しい総額の {倍率:.2f}倍。この値が出たら粒度ミス")

    # --- 読み込み内容 ---
    見出しを出す("読み込み内容")
    print(f"  明細数 : {結果['明細数']:,}")
    print(f"  契約数 : {結果['契約数']:,}")
    print(f"  顧客数 : {結果['顧客数']:,}")
    print(f"  期間   : {結果['期間開始']} 〜 {結果['期間終了']}")


def 既知の正解値と突き合わせる(結果):
    """付属Excelの既知の値と一致するか確認する。

    ちがっていても中止はしない (別のExcelなら当然ちがうため)。
    ずれた項目のリストを返す。
    """
    見出しを出す("既知の正解値との突き合わせ")

    ずれた項目 = []
    for 項目名, 正解 in 既知の正解値.items():
        実際 = 結果[項目名]
        if 実際 == 正解:
            print(f"[OK  ] {項目名:<14} {実際:>15,}")
        else:
            差 = 実際 - 正解
            print(f"[警告] {項目名:<14} {実際:>15,}  (期待 {正解:,} / 差 {差:+,})")
            ずれた項目.append(項目名)

    if ずれた項目:
        print()
        print("  付属のExcel以外を読んだ場合は、ここがずれるのが正常です。")

    return ずれた項目


def upload_historyに記録する(conn, excel_path, 結果, 警告一覧):
    """取り込みの履歴を残す。最新行の日時を画面の「データ最終更新」に出す。"""
    import json

    メッセージ = json.dumps(警告一覧, ensure_ascii=False)

    conn.execute(
        """
        INSERT INTO upload_history
            (filename, uploaded_at, file_size, item_count,
             contract_count, total_revenue, status, message, backup_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            excel_path.name,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            excel_path.stat().st_size,
            結果["明細数"],
            結果["契約数"],
            結果["総売上"],
            "success",
            メッセージ,
            None,  # 初回投入なのでバックアップは無い
        ),
    )


def main():
    excel_path = config.EXCEL_PATH
    db_path = config.DB_PATH

    見出しを出す("レンタル売上データ 取り込み")
    print(f"  読み込み元 : {excel_path}")
    print(f"  書き込み先 : {db_path}")

    if not excel_path.exists():
        print(f"\n[NG] Excelファイルがありません: {excel_path}")
        return 1

    # --- 1. 読み込み + 2. 構造の検証 ---
    try:
        契約明細, 商品マスタ = etl.read_excel(excel_path)
        etl.validate_structure(契約明細, 商品マスタ)
    except etl.構造エラー as エラー:
        print(f"\n[NG] 構造の問題で取り込みを中止しました\n     {エラー}")
        return 1

    print(f"\n  読み込み完了: {len(契約明細):,}行 / 商品マスタ {len(商品マスタ)}行")

    # --- 3. テーブルの組み立て ---
    tables = etl.build_all(契約明細, 商品マスタ)

    # --- 4. 検算 ---
    結果 = etl.check_amounts(契約明細, 商品マスタ, tables)
    検算レポートを出す(結果)

    # --- 5. テーブル同士の整合 (ここが合わないのは変換のバグ) ---
    整合の問題 = etl.check_tables_consistency(tables)

    # 初回投入では按分のずれも中止の理由にする。
    # (画面からのアップロードでは警告にとどめ、判断をユーザーに委ねる。
    #  CLIは既知のファイルを入れる用途なので、ずれていたら止めた方がよい)
    if not 結果["按分と総売上が一致"]:
        差 = 結果["按分合計"] - 結果["総売上"]
        整合の問題.append(f"按分の合計が総売上と一致しません (差 {差:+,}円)")

    if 整合の問題:
        print()
        for 問題 in 整合の問題:
            print(f"[NG] {問題}")
        print("\n  変換のバグです。DBには何も書き込んでいません。")
        return 1

    ずれた項目 = 既知の正解値と突き合わせる(結果)

    # 履歴に残す警告をまとめる
    警告一覧 = []
    if 結果["明細計の一致率"] != 100.0:
        警告一覧.append(f"明細計の一致率が {結果['明細計の一致率']:.2f}%")
    if 結果["マスタ未登録の商品"]:
        警告一覧.append(f"商品マスタに無い商品が {len(結果['マスタ未登録の商品'])}件")
    if ずれた項目:
        警告一覧.append(f"既知の正解値とずれた項目: {ずれた項目}")

    # --- 6. DBへ書き込み + 7. 履歴 ---
    見出しを出す("SQLiteへの書き込み")

    conn = get_connection(db_path)
    try:
        create_schema(conn)

        # with conn: を抜けるときにコミットされる。例外が出たらロールバックされる
        with conn:
            etl.replace_tables(conn, tables)
            upload_historyに記録する(conn, excel_path, 結果, 警告一覧)

        # 索引の統計を取り直す。SQLiteの実行計画がこれを見て結合の順序を決める
        conn.execute("ANALYZE")
        conn.commit()
    finally:
        conn.close()

    # 書き込んだ結果をDB側から数え直して表示する
    conn = get_connection(db_path)
    try:
        for テーブル名 in ["products", "contracts", "contract_items", "monthly_revenue"]:
            件数 = conn.execute(f"SELECT COUNT(*) FROM {テーブル名}").fetchone()[0]
            print(f"  {テーブル名:<18} {件数:>8,}行")

        # DBから総売上を出し直して、Excel側の値と一致するか確認する
        db総売上 = conn.execute(
            """
            SELECT (SELECT SUM(line_total) FROM contract_items)
                 + (SELECT SUM(shipping_fee) FROM contracts)
            """
        ).fetchone()[0]
        db按分合計 = conn.execute("SELECT SUM(recognized_amount) FROM monthly_revenue").fetchone()[0]
    finally:
        conn.close()

    print()
    print(f"  DBの総売上   : {円(db総売上)}")
    print(f"  DBの按分合計 : {円(db按分合計)}")

    if db総売上 != 結果["総売上"] or db按分合計 != 結果["総売上"]:
        print("\n[NG] DBに書いた値がExcelの検算値と一致しません")
        return 1

    print("\n  取り込み完了")
    return 0


if __name__ == "__main__":
    sys.exit(main())
