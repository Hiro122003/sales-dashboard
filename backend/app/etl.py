"""Excel → DBテーブルの変換と検算。

初回投入 (scripts/load_excel.py) と、画面からのアップロード (フェーズ6) の
**両方がこのモジュールを使う**。検証用に別実装を書かないこと。
同じ変換・同じ検算を通ることが「取り込んだデータが壊れていない」の根拠になる。

粒度についての注意:
    Excelの1行は「明細」。契約日・顧客名・配送料・契約金額合計といった
    契約単位の値が、その契約の全明細行にコピーされている。
    明細粒度のまま契約単位の値を合計すると4.20倍に膨らむ。
"""

import pandas as pd

from . import config

# ---------------------------------------------------------------
# Excelの列名 → DBの列名
# ---------------------------------------------------------------

# 契約シートの必須列。1つでも欠けたら取り込みを拒否する。
# 「契約金額合計」は派生列なのでDBには入れないが、Excelには在ることを求める
# (検算6 で Σ明細計 + 配送料 と突き合わせるため)。
REQUIRED_CONTRACT_COLUMNS = [
    "契約ID",
    "契約日",
    "顧客区分",
    "顧客名",
    "地域",
    "レンタル期間(月)",
    "契約終了日",
    "ステータス",
    "明細ID",
    "商品カテゴリ",
    "商品名",
    "数量",
    "月額単価",
    "取付費単価",
    "配送料",
    "明細計",
    "契約金額合計",
]

REQUIRED_PRODUCT_COLUMNS = [
    "商品カテゴリ",
    "商品名",
    "月額(下限)",
    "月額(上限)",
    "取付費(下限)",
    "取付費(上限)",
]


class 構造エラー(Exception):
    """列やシートが足りないなど、取り込みを続行できない問題。"""


# ---------------------------------------------------------------
# 読み込み
# ---------------------------------------------------------------


def read_excel(excel_source):
    """Excelから2つのシートを読む。

    excel_source はファイルのパスでも、BytesIO のようなファイル的オブジェクトでもよい。
    アップロードされたファイルは受け取った中身をそのまま渡せるようにするため。

    ExcelFile を1度だけ開いて両シートを読む。
    パスを2回渡す形にすると、ファイル的オブジェクトでは
    1回目の読み込みで最後まで進んでしまい2回目が空になる。

    シートが無ければ 構造エラー を投げる (拒否レベルの問題)。
    """
    excel = pd.ExcelFile(excel_source)
    シート名一覧 = excel.sheet_names

    不足シート = []
    for 必要なシート in [config.SHEET_CONTRACTS, config.SHEET_PRODUCTS]:
        if 必要なシート not in シート名一覧:
            不足シート.append(必要なシート)

    if 不足シート:
        raise 構造エラー(f"シートが見つかりません: {不足シート} (実際: {シート名一覧})")

    契約明細 = pd.read_excel(excel, sheet_name=config.SHEET_CONTRACTS)
    商品マスタ = pd.read_excel(excel, sheet_name=config.SHEET_PRODUCTS)

    return 契約明細, 商品マスタ


def validate_structure(契約明細, 商品マスタ):
    """列の過不足と型変換の可否を調べる。問題があれば 構造エラー を投げる。

    ここで見るのは「拒否」レベルの問題だけ。
    金額が合わないといった内容の問題は check_amounts() で扱う。
    """
    不足列 = []
    for 列名 in REQUIRED_CONTRACT_COLUMNS:
        if 列名 not in 契約明細.columns:
            不足列.append(列名)
    if 不足列:
        raise 構造エラー(f"「{config.SHEET_CONTRACTS}」に必須列がありません: {不足列}")

    不足列 = []
    for 列名 in REQUIRED_PRODUCT_COLUMNS:
        if 列名 not in 商品マスタ.columns:
            不足列.append(列名)
    if 不足列:
        raise 構造エラー(f"「{config.SHEET_PRODUCTS}」に必須列がありません: {不足列}")

    # 日付列が日付として読めているか
    for 列名 in ["契約日", "契約終了日"]:
        変換後 = pd.to_datetime(契約明細[列名], errors="coerce")
        変換できない行 = 契約明細.index[変換後.isna()].tolist()
        if 変換できない行:
            raise 構造エラー(
                f"「{列名}」が日付として読めない行があります (先頭5件の行番号: {変換できない行[:5]})"
            )

    # 数値列が数値として読めているか。配送料は契約の先頭行だけに入るので空欄を許す
    数値列 = ["レンタル期間(月)", "数量", "月額単価", "取付費単価", "明細計", "契約金額合計"]
    for 列名 in 数値列:
        変換後 = pd.to_numeric(契約明細[列名], errors="coerce")
        変換できない行 = 契約明細.index[変換後.isna()].tolist()
        if 変換できない行:
            raise 構造エラー(
                f"「{列名}」が数値として読めない行があります (先頭5件の行番号: {変換できない行[:5]})"
            )

    # 明細IDが重複していると主キーに使えない
    重複数 = 契約明細["明細ID"].duplicated().sum()
    if 重複数 > 0:
        raise 構造エラー(f"明細IDが重複しています ({重複数}件)")


# ---------------------------------------------------------------
# テーブルの組み立て
# ---------------------------------------------------------------


def build_contracts(契約明細):
    """contracts テーブルを組み立てる。

    粒度: 契約 (1行 = 1契約)。明細行から契約単位の値を1つに畳む。
    """
    # 契約単位の値は全明細行に同じ値がコピーされているので first で取る。
    # 配送料だけは契約の先頭行にしか入っていない (残りは空欄) ので sum で拾う。
    契約 = 契約明細.groupby("契約ID", as_index=False).agg(
        contract_date=("契約日", "first"),
        customer_type=("顧客区分", "first"),
        customer_name=("顧客名", "first"),
        region=("地域", "first"),
        rental_months=("レンタル期間(月)", "first"),
        end_date=("契約終了日", "first"),
        status=("ステータス", "first"),
        shipping_fee=("配送料", "sum"),
    )
    契約 = 契約.rename(columns={"契約ID": "contract_id"})

    # 年度は4月始まり。3月までは前年の年度に属する
    契約日 = pd.to_datetime(契約["contract_date"])
    年度 = 契約日.dt.year.where(契約日.dt.month >= config.FISCAL_YEAR_START_MONTH, 契約日.dt.year - 1)
    契約["fiscal_year"] = 年度

    # 配送料は groupby sum で float になっているので整数に戻す
    契約["shipping_fee"] = 契約["shipping_fee"].astype("int64")

    # SQLiteには日付型が無いので ISO形式の文字列で入れる
    契約["contract_date"] = pd.to_datetime(契約["contract_date"]).dt.strftime("%Y-%m-%d")
    契約["end_date"] = pd.to_datetime(契約["end_date"]).dt.strftime("%Y-%m-%d")

    列の順番 = [
        "contract_id",
        "contract_date",
        "customer_type",
        "customer_name",
        "region",
        "rental_months",
        "end_date",
        "status",
        "shipping_fee",
        "fiscal_year",
    ]
    return 契約[列の順番]


def build_contract_items(契約明細):
    """contract_items テーブルを組み立てる。

    粒度: 明細 (1行 = 1明細)。Excelの行をそのまま使う。
    配送料と契約金額合計は契約単位の値なので、ここには入れない。
    """
    明細 = 契約明細.rename(
        columns={
            "明細ID": "item_id",
            "契約ID": "contract_id",
            "商品カテゴリ": "category",
            "商品名": "product_name",
            "数量": "quantity",
            "月額単価": "monthly_price",
            "取付費単価": "setup_fee",
            "明細計": "line_total",
        }
    )

    列の順番 = [
        "item_id",
        "contract_id",
        "category",
        "product_name",
        "quantity",
        "monthly_price",
        "setup_fee",
        "line_total",
    ]
    return 明細[列の順番]


def build_products(商品マスタ):
    """products テーブルを組み立てる。粒度: 商品 (カテゴリ + 商品名)。"""
    マスタ = 商品マスタ.rename(
        columns={
            "商品カテゴリ": "category",
            "商品名": "product_name",
            "月額(下限)": "monthly_min",
            "月額(上限)": "monthly_max",
            "取付費(下限)": "setup_min",
            "取付費(上限)": "setup_max",
        }
    )

    列の順番 = ["category", "product_name", "monthly_min", "monthly_max", "setup_min", "setup_max"]
    return マスタ[列の順番]


def build_monthly_revenue(contracts, contract_items):
    """monthly_revenue テーブル (按分済み月次) を組み立てる。

    粒度: 契約 × 経過月 (1行 = ある契約のある1ヶ月)。

    按分のルール:
        月額合計 = Σ(数量 × 月額単価)          … 毎月おなじ額を計上する
        初期費用 = Σ(数量 × 取付費単価) + 配送料 … 契約の初月にだけ計上する
        認識売上 = 月額合計 + 初期費用

    この合計は契約売上 (Σ明細計 + 配送料) と1円も違わず一致する。
    月額合計 × 期間 + 初期費用 = 契約売上 という式が成り立つため、丸め誤差は発生しない。
    """
    # --- 契約ごとに月額合計と取付費合計を出す ---
    明細 = contract_items.copy()
    明細["月額小計"] = 明細["quantity"] * 明細["monthly_price"]
    明細["取付費小計"] = 明細["quantity"] * 明細["setup_fee"]

    契約ごとの金額 = 明細.groupby("contract_id", as_index=False).agg(
        monthly_amount=("月額小計", "sum"),
        setup_total=("取付費小計", "sum"),
    )

    # --- 契約側の属性 (契約日・期間・配送料) と突き合わせる ---
    契約の属性 = contracts[["contract_id", "contract_date", "rental_months", "shipping_fee"]]
    元データ = 契約の属性.merge(契約ごとの金額, on="contract_id", how="left")
    元データ = 元データ.reset_index(drop=True)

    # 初期費用 = 取付費の合計 + 配送料
    元データ["initial_amount"] = 元データ["setup_total"] + 元データ["shipping_fee"]

    # --- 契約1件を rental_months 行に展開する ---
    # 6ヶ月契約なら同じ行を6回くり返し、あとで経過月 0〜5 を振る
    繰り返し回数 = 元データ["rental_months"].to_numpy()
    展開 = 元データ.loc[元データ.index.repeat(繰り返し回数)].copy()
    展開["elapsed_month"] = 展開.groupby("contract_id").cumcount()

    # --- 計上月 = 契約日の年月 + 経過月 ---
    # Period を使うと年またぎ (2024-12 + 1ヶ月 → 2025-01) を自分で書かずに済む
    契約年月 = pd.PeriodIndex(pd.to_datetime(展開["contract_date"]), freq="M")
    計上年月 = 契約年月 + 展開["elapsed_month"].to_numpy()
    展開["month"] = 計上年月.astype(str)

    # --- 初期費用は初月 (経過月0) の行にだけ残す ---
    初月以外 = 展開["elapsed_month"] != 0
    展開.loc[初月以外, "initial_amount"] = 0

    展開["recognized_amount"] = 展開["monthly_amount"] + 展開["initial_amount"]

    列の順番 = [
        "contract_id",
        "month",
        "elapsed_month",
        "monthly_amount",
        "initial_amount",
        "recognized_amount",
    ]
    return 展開[列の順番].reset_index(drop=True)


def build_all(契約明細, 商品マスタ):
    """4テーブルをまとめて組み立てて辞書で返す。"""
    contracts = build_contracts(契約明細)
    contract_items = build_contract_items(契約明細)
    products = build_products(商品マスタ)
    monthly_revenue = build_monthly_revenue(contracts, contract_items)

    return {
        "contracts": contracts,
        "contract_items": contract_items,
        "products": products,
        "monthly_revenue": monthly_revenue,
    }


# ---------------------------------------------------------------
# 検算
# ---------------------------------------------------------------


def check_amounts(契約明細, 商品マスタ, tables):
    """01で行った検算をそのまま実行し、結果を辞書で返す。

    ここで返すのは「内容」の検証結果。数値を返すだけで例外は投げない。
    どこまでを許すかは呼び出し側 (CLI / アップロードAPI) が決める。
    """
    結果 = {}

    # --- 検算5: 明細計 = 数量×月額単価×期間 + 数量×取付費単価 ---
    # 取付費は数量倍する。数量倍しない式だと一致率88.69%にしかならない
    月額分 = 契約明細["数量"] * 契約明細["月額単価"] * 契約明細["レンタル期間(月)"]
    取付費分 = 契約明細["数量"] * 契約明細["取付費単価"]
    明細計の計算値 = 月額分 + 取付費分

    一致件数 = int((明細計の計算値 == 契約明細["明細計"]).sum())
    結果["明細計の一致件数"] = 一致件数
    結果["明細数"] = len(契約明細)
    結果["明細計の一致率"] = 一致件数 / len(契約明細) * 100

    # --- 売上の総額 ---
    # 明細計は明細ごとに独立、配送料は契約に1つ。どちらも加算可能な事実
    明細計合計 = int(契約明細["明細計"].sum())
    配送料合計 = int(契約明細["配送料"].sum())
    総売上 = 明細計合計 + 配送料合計

    結果["明細計合計"] = 明細計合計
    結果["配送料合計"] = 配送料合計
    結果["総売上"] = 総売上

    # --- 検算6: 契約金額合計 = Σ明細計 + 配送料 (契約ごと) ---
    契約ごと = 契約明細.groupby("契約ID").agg(
        明細計の和=("明細計", "sum"),
        配送料=("配送料", "sum"),
        契約金額合計=("契約金額合計", "first"),
    )
    契約ごとの計算値 = 契約ごと["明細計の和"] + 契約ごと["配送料"]
    契約一致件数 = int((契約ごとの計算値 == 契約ごと["契約金額合計"]).sum())

    結果["契約数"] = len(契約ごと)
    結果["契約金額の一致件数"] = 契約一致件数
    結果["契約金額の一致率"] = 契約一致件数 / len(契約ごと) * 100

    # 明細粒度のまま契約金額合計を足すといくつになるか (粒度ミス時に出る値)
    結果["粒度ミス時の値"] = int(契約明細["契約金額合計"].sum())

    # --- 検算7: 按分の合計が契約売上の合計と一致するか ---
    按分合計 = int(tables["monthly_revenue"]["recognized_amount"].sum())
    結果["按分合計"] = 按分合計
    結果["按分の行数"] = len(tables["monthly_revenue"])
    結果["按分と総売上が一致"] = 按分合計 == 総売上

    # --- 検算8: 商品マスタに無い商品が明細に無いか ---
    明細の商品 = set(zip(契約明細["商品カテゴリ"], 契約明細["商品名"]))
    マスタの商品 = set(zip(商品マスタ["商品カテゴリ"], 商品マスタ["商品名"]))
    マスタ未登録 = sorted(明細の商品 - マスタの商品)
    結果["マスタ未登録の商品"] = マスタ未登録

    # --- 参考情報 ---
    結果["顧客数"] = int(契約明細["顧客名"].nunique())
    結果["期間開始"] = str(pd.to_datetime(契約明細["契約日"]).min().date())
    結果["期間終了"] = str(pd.to_datetime(契約明細["契約日"]).max().date())

    return 結果


def check_tables_consistency(tables):
    """組み立てたテーブル同士の**構造的な**整合を調べる。

    ここが合わないのは変換のバグなので、呼び出し側は取り込みを中止すべき。
    問題があればメッセージのリストを返す (空リストなら問題なし)。

    ★按分の合計と契約売上の比較はここに入れない。★
    入力の明細計が式と合わないと按分もずれるが、それは「変換のバグ」ではなく
    「元データの内容の問題」であり、警告して判断を委ねるべきもの
    (設計書1.7の検証7)。その比較は check_amounts() の
    「按分と総売上が一致」で報告している。
    """
    問題 = []

    contracts = tables["contracts"]
    contract_items = tables["contract_items"]
    monthly_revenue = tables["monthly_revenue"]

    # 按分の行数は Σレンタル期間 になるはず
    期待する行数 = int(contracts["rental_months"].sum())
    if len(monthly_revenue) != 期待する行数:
        問題.append(f"按分の行数が想定と違います (実際 {len(monthly_revenue):,} / 期待 {期待する行数:,})")

    # 明細の contract_id がすべて contracts に存在するか
    契約IDの集合 = set(contracts["contract_id"])
    明細の契約ID = set(contract_items["contract_id"])
    親のない明細 = 明細の契約ID - 契約IDの集合
    if 親のない明細:
        問題.append(f"contracts に存在しない contract_id を持つ明細があります ({len(親のない明細)}件)")

    return 問題


# ---------------------------------------------------------------
# DBへの書き込み
# ---------------------------------------------------------------

# 列の順番は build_*() が返すDataFrameの順番と合わせてある。
# INSERT文を明示的に書いているのは、どの列に何を入れているかを見えるようにするため。
INSERT_SQL = {
    "contracts": """
        INSERT INTO contracts
            (contract_id, contract_date, customer_type, customer_name, region,
             rental_months, end_date, status, shipping_fee, fiscal_year)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
    "contract_items": """
        INSERT INTO contract_items
            (item_id, contract_id, category, product_name,
             quantity, monthly_price, setup_fee, line_total)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """,
    "products": """
        INSERT INTO products
            (category, product_name, monthly_min, monthly_max, setup_min, setup_max)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
    "monthly_revenue": """
        INSERT INTO monthly_revenue
            (contract_id, month, elapsed_month,
             monthly_amount, initial_amount, recognized_amount)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
}

# 消す順番。外部キーで参照している側から先に消す
DELETE_ORDER = ["monthly_revenue", "contract_items", "contracts", "products"]

# 入れる順番。参照される側から先に入れる
INSERT_ORDER = ["products", "contracts", "contract_items", "monthly_revenue"]


def replace_tables(conn, tables):
    """4テーブルの中身を全置換する。

    upload_history は消さない (取り込みの履歴なので残す)。
    呼び出し側でトランザクションを張ること (with conn: の中で呼ぶ)。
    """
    for テーブル名 in DELETE_ORDER:
        conn.execute(f"DELETE FROM {テーブル名}")

    for テーブル名 in INSERT_ORDER:
        df = tables[テーブル名]

        # DataFrameを行タプルのリストに直す。executemany はこの形を受け取る
        行データ = list(df.itertuples(index=False, name=None))

        conn.executemany(INSERT_SQL[テーブル名], 行データ)
