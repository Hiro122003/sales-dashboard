"""売上まわりの集計。画面1 (売上サマリー) と /api/revenue/* が使う。

売上には2つの基準がある。取り違えると数字が変わるので、必ずどちらか明示して呼ぶ。

    契約ベース (contract) … 契約日に契約総額を全額計上する。受注高・営業成績
    按分ベース (accrual)  … 契約期間の各月に月額を配分する。認識売上・事業の実態

契約ベースの合計 = 按分ベースの合計 (期間で切らなければ1円も違わない)。
ただし按分は契約期間ぶん未来 (最長 2029-02) まで伸びるため、
データ期間 (2024-04〜2026-03) で切ると按分の方が小さくなる。
"""

from .base import accrual_source, contract_revenue_subquery, rows_to_dicts

# 売上基準の指定に使う文字列
BASIS_CONTRACT = "contract"
BASIS_ACCRUAL = "accrual"


def get_total_revenue(conn, f):
    """総売上とその内訳。

    粒度: 契約を合計する
    金額: Σ明細計 + 配送料 (カテゴリ絞り込み中は配送料なし)
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT COALESCE(SUM(revenue), 0)              AS 総売上,
               COALESCE(SUM(line_total_sum), 0)       AS 明細計,
               COALESCE(SUM(shipping_fee), 0)         AS 配送料,
               COUNT(*)                               AS 契約数,
               COUNT(DISTINCT customer_name)          AS 顧客数,
               COALESCE(SUM(item_count), 0)           AS 明細数,
               COALESCE(SUM(quantity_sum), 0)         AS 台数
        FROM ({サブクエリ})
    """
    行 = conn.execute(sql, パラメータ).fetchone()
    結果 = dict(行)

    # 配送料を含んだ数字かどうかを必ず添えて返す。
    # カテゴリ絞り込み中は「明細計のみ」になるため、画面側で注記できるようにする
    結果["配送料を含む"] = f.is_shipping_included()

    if 結果["契約数"] > 0:
        結果["平均契約額"] = 結果["総売上"] / 結果["契約数"]
    else:
        結果["平均契約額"] = 0

    return 結果


def get_grain_trap_total(conn, f):
    """**わざと間違えた集計**の値を返す。粒度トラップの説明に使う。

    元Excelの「契約金額合計」列は契約単位の値が全明細行にコピーされた派生列で、
    そのまま合計すると総額の4.20倍 (84.4億円) に膨らむ。
    DBにはこの列を持たせていないが、
        契約売上 × その契約の明細数 を全契約で合計する
    ことで同じ値を再現できる。

    **この値を売上として使わないこと。** レポートで「こう間違えると
    こうなる」を示すためだけの関数。
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT COALESCE(SUM(revenue * item_count), 0) AS 誤った合計
        FROM ({サブクエリ})
    """
    return conn.execute(sql, パラメータ).fetchone()["誤った合計"]


def get_revenue_composition(conn, f):
    """継続収益 (月額) と初期費用 (取付費 + 配送料) の内訳。

    ★比率を出すときの注意★
    按分は契約期間ぶん未来まで伸びるので、どこまでの月を数えるかで比率が変わる。

        全期間 (2029-02まで)          … 継続 94.0% / 初期 6.0%
        データ期間内 (2024-04〜2026-03) … 継続 89.5% / 初期 10.5%

    初期費用の実額 (120,914,700円) はどちらでも同じで、変わるのは分母だけ。
    どちらの数字なのか分からなくなるのを防ぐため、両方を返す。
    画面に出すときは必ずどちらの期間かを併記すること。
    """
    源 = accrual_source(f)

    sql = f"""
        SELECT {源['monthly_expr']} AS 継続収益,
               {源['initial_expr']} AS 初期費用
        {源['from_where']}
    """
    行 = conn.execute(sql, 源["params"]).fetchone()

    継続収益 = 行["継続収益"] or 0
    初期費用 = 行["初期費用"] or 0
    合計 = 継続収益 + 初期費用

    結果 = {
        "継続収益": 継続収益,
        "初期費用": 初期費用,
        "合計": 合計,
    }

    if 合計 > 0:
        結果["継続収益比率"] = 継続収益 / 合計 * 100
        結果["初期費用比率"] = 初期費用 / 合計 * 100
    else:
        結果["継続収益比率"] = 0
        結果["初期費用比率"] = 0

    # この比率がどの期間で割ったものかを明示する
    結果["対象期間"] = {"開始": f.date_from, "終了": f.date_to}
    結果["期間で絞っている"] = bool(f.date_from or f.date_to)

    return 結果


def get_kpi(conn, f):
    """KPIカード用の指標セット。画面1の先頭に出す。"""
    合計 = get_total_revenue(conn, f)
    内訳 = get_revenue_composition(conn, f)

    return {
        "総売上": 合計["総売上"],
        "明細計": 合計["明細計"],
        "配送料": 合計["配送料"],
        "配送料を含む": 合計["配送料を含む"],
        "契約数": 合計["契約数"],
        "顧客数": 合計["顧客数"],
        "明細数": 合計["明細数"],
        "平均契約額": 合計["平均契約額"],
        "継続収益": 内訳["継続収益"],
        "初期費用": 内訳["初期費用"],
        "継続収益比率": 内訳["継続収益比率"],
        "初期費用比率": 内訳["初期費用比率"],
        # 比率がどの期間のものかを画面で注記するために渡す
        "比率の対象期間": 内訳["対象期間"],
    }


def get_monthly_revenue(conn, f, basis=BASIS_CONTRACT):
    """月次売上。basis で契約ベース / 按分ベースを切り替える。

    粒度: 月 (1行 = 1ヶ月)

    契約ベース … 契約日の月に契約総額を全額計上する
    按分ベース … 計上月ごとに月額 + (初月のみ初期費用) を計上する
    """
    if basis == BASIS_CONTRACT:
        サブクエリ, パラメータ = contract_revenue_subquery(f)
        sql = f"""
            SELECT substr(contract_date, 1, 7) AS month,
                   SUM(revenue)                AS revenue,
                   COUNT(*)                    AS contract_count
            FROM ({サブクエリ})
            GROUP BY month
            ORDER BY month
        """
        return rows_to_dicts(conn.execute(sql, パラメータ))

    if basis == BASIS_ACCRUAL:
        源 = accrual_source(f)
        sql = f"""
            SELECT mr.month                                       AS month,
                   {源['monthly_expr']} + {源['initial_expr']}     AS revenue,
                   COUNT(DISTINCT mr.contract_id)                 AS contract_count
            {源['from_where']}
            GROUP BY mr.month
            ORDER BY mr.month
        """
        return rows_to_dicts(conn.execute(sql, 源["params"]))

    raise ValueError(f"basis は '{BASIS_CONTRACT}' か '{BASIS_ACCRUAL}' を指定してください: {basis}")


def get_revenue_breakdown(conn, f):
    """認識売上の内訳 (月額 vs 初期費用) を月ごとに出す。積み上げ棒グラフ用。

    粒度: 月 (1行 = 1ヶ月)
    按分ベース専用。契約ベースには「その月の月額」という概念が無いため。
    """
    源 = accrual_source(f)

    sql = f"""
        SELECT mr.month           AS month,
               {源['monthly_expr']} AS 月額,
               {源['initial_expr']} AS 初期費用
        {源['from_where']}
        GROUP BY mr.month
        ORDER BY mr.month
    """
    return rows_to_dicts(conn.execute(sql, 源["params"]))


def get_fiscal_summary(conn, f):
    """年度別の売上と契約数。年度は4月始まり (取り込み時に計算済み)。

    粒度: 年度 (1行 = 1年度)
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT fiscal_year                   AS fiscal_year,
               SUM(revenue)                  AS revenue,
               COUNT(*)                      AS contract_count,
               COUNT(DISTINCT customer_name) AS customer_count
        FROM ({サブクエリ})
        GROUP BY fiscal_year
        ORDER BY fiscal_year
    """
    return rows_to_dicts(conn.execute(sql, パラメータ))


def get_fiscal_monthly(conn, f):
    """年度 × 月 の売上。前年同月比の折れ線と、ヒートマップの両方で使う。

    粒度: 年度 × 月 (1行 = ある年度のある月)
    契約ベースで集計する。

    fiscal_month は年度内の並び順 (4月 = 1 … 3月 = 12)。
    暦の月順に並べると年度の途中で切れてしまうため、この列で並べ替える。
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT fiscal_year                                 AS fiscal_year,
               substr(contract_date, 1, 7)                 AS month,
               CAST(substr(contract_date, 6, 2) AS INTEGER) AS month_num,
               SUM(revenue)                                AS revenue,
               COUNT(*)                                    AS contract_count
        FROM ({サブクエリ})
        GROUP BY fiscal_year, month
        ORDER BY fiscal_year, month
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    # 年度内の並び順を付ける。4月を1、3月を12にする
    for 行 in 行一覧:
        暦の月 = 行["month_num"]
        if 暦の月 >= 4:
            行["fiscal_month"] = 暦の月 - 3
        else:
            行["fiscal_month"] = 暦の月 + 9

    return 行一覧


def get_fiscal_waterfall(conn, f):
    """FY2024 → FY2025 の増減を要因に分解する。ウォーターフォール用。

    粒度: カテゴリ (1行 = 1カテゴリの増減) + 配送料
    カテゴリ別の内訳は line_total のみで出し、配送料は別項目として並べる。
    按分せず分けて出すのは「元データに無い情報を作らない」ため。
    """
    from .base import filtered_items_subquery

    明細サブクエリ, 明細パラメータ = filtered_items_subquery(f)

    # --- カテゴリごとの年度差 ---
    sql = f"""
        SELECT category                                                    AS category,
               SUM(CASE WHEN fiscal_year = 2024 THEN line_total ELSE 0 END) AS fy2024,
               SUM(CASE WHEN fiscal_year = 2025 THEN line_total ELSE 0 END) AS fy2025
        FROM ({明細サブクエリ})
        GROUP BY category
        ORDER BY category
    """
    カテゴリ別 = rows_to_dicts(conn.execute(sql, 明細パラメータ))

    項目一覧 = []
    for 行 in カテゴリ別:
        項目一覧.append(
            {
                "項目": 行["category"],
                "fy2024": 行["fy2024"],
                "fy2025": 行["fy2025"],
                "増減": 行["fy2025"] - 行["fy2024"],
            }
        )

    # --- 配送料の年度差 (カテゴリに割り振らず単独の項目として置く) ---
    if f.is_shipping_included():
        サブクエリ, パラメータ = contract_revenue_subquery(f)
        sql = f"""
            SELECT SUM(CASE WHEN fiscal_year = 2024 THEN shipping_fee ELSE 0 END) AS fy2024,
                   SUM(CASE WHEN fiscal_year = 2025 THEN shipping_fee ELSE 0 END) AS fy2025
            FROM ({サブクエリ})
        """
        行 = conn.execute(sql, パラメータ).fetchone()
        項目一覧.append(
            {
                "項目": "配送料",
                "fy2024": 行["fy2024"] or 0,
                "fy2025": 行["fy2025"] or 0,
                "増減": (行["fy2025"] or 0) - (行["fy2024"] or 0),
            }
        )

    return 項目一覧
