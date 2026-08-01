"""顧客まわりの集計。画面3 (顧客分析) と /api/customers/* が使う。

顧客は customer_name で識別する (顧客IDの列が元データに無いため)。
名前と顧客区分の組み合わせは1対1になっていることを確認済み
(325名 = 名前+区分の組み合わせ数)。

売上は契約単位なので Σ明細計 + 配送料。カテゴリ絞り込み中は配送料を含めない。
"""

from .base import contract_revenue_subquery, rows_to_dicts


def get_customer_summary(conn, f):
    """顧客区分別の売上・顧客数・契約数・LTV。

    粒度: 顧客区分 (1行 = 個人 / 法人)

    LTV は「1顧客あたりの累計売上」。データ期間が2年ちょうどなので
    2年間の累計であり、生涯価値の推定値ではない。
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT customer_type                 AS customer_type,
               COUNT(DISTINCT customer_name) AS customer_count,
               COUNT(*)                      AS contract_count,
               SUM(revenue)                  AS revenue
        FROM ({サブクエリ})
        GROUP BY customer_type
        ORDER BY revenue DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    for 行 in 行一覧:
        if 行["customer_count"] > 0:
            行["ltv"] = 行["revenue"] / 行["customer_count"]
            行["contracts_per_customer"] = 行["contract_count"] / 行["customer_count"]
        else:
            行["ltv"] = 0
            行["contracts_per_customer"] = 0

        if 行["contract_count"] > 0:
            行["avg_contract"] = 行["revenue"] / 行["contract_count"]
        else:
            行["avg_contract"] = 0

    return 行一覧


def get_top_customers(conn, f, n=20):
    """売上上位の顧客。DataTable と散布図で使う。

    粒度: 顧客 (1行 = 1顧客)
    n=None を渡すと全顧客を返す (集中度カーブが使う)。
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT customer_name    AS customer_name,
               customer_type    AS customer_type,
               region           AS region,
               COUNT(*)         AS contract_count,
               SUM(revenue)     AS revenue,
               AVG(revenue)     AS avg_contract,
               MIN(contract_date) AS first_contract,
               MAX(contract_date) AS last_contract
        FROM ({サブクエリ})
        GROUP BY customer_name, customer_type
        ORDER BY revenue DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    # 全体に対する構成比と順位を付ける (上位n件に切る前に全体で計算する)
    売上合計 = 0
    for 行 in 行一覧:
        売上合計 += 行["revenue"]

    順位 = 0
    for 行 in 行一覧:
        順位 += 1
        行["rank"] = 順位
        if 売上合計 > 0:
            行["share"] = 行["revenue"] / 売上合計 * 100
        else:
            行["share"] = 0

    if n is None:
        return 行一覧
    return 行一覧[:n]


def get_concentration(conn, f):
    """売上集中度カーブ。上位何%の顧客で売上の何%を占めるか。

    粒度: 顧客 (1行 = 1顧客。売上の多い順に累積していく)

    完全に均等なら対角線になる。実際は上位10顧客で69.9%と極端に偏る。
    """
    顧客一覧 = get_top_customers(conn, f, n=None)

    売上合計 = 0
    for 行 in 顧客一覧:
        売上合計 += 行["revenue"]

    顧客数 = len(顧客一覧)
    カーブ = []
    累積売上 = 0

    for 番号, 行 in enumerate(顧客一覧, start=1):
        累積売上 += 行["revenue"]

        点 = {
            "rank": 番号,
            "customer_name": 行["customer_name"],
            "customer_type": 行["customer_type"],
            "revenue": 行["revenue"],
            "cumulative_revenue": 累積売上,
            "customer_share": 番号 / 顧客数 * 100 if 顧客数 > 0 else 0,
            "revenue_share": 累積売上 / 売上合計 * 100 if 売上合計 > 0 else 0,
        }
        カーブ.append(点)

    return カーブ


def get_repeat(conn, f):
    """リピート回数別の顧客数。グループ棒グラフ用。

    粒度: リピート区分 × 顧客区分

    契約回数で顧客を区分する。1回だけの顧客と、何度も借りる顧客の比率を見る。
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT customer_name AS customer_name,
               customer_type AS customer_type,
               COUNT(*)      AS contract_count,
               SUM(revenue)  AS revenue
        FROM ({サブクエリ})
        GROUP BY customer_name, customer_type
    """
    顧客一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    def 区分に振り分ける(契約回数):
        # 回数が増えるほど人数が減るので、上の方はまとめて数える
        if 契約回数 == 1:
            return "1回"
        if 契約回数 == 2:
            return "2回"
        if 契約回数 <= 5:
            return "3〜5回"
        if 契約回数 <= 10:
            return "6〜10回"
        return "11回以上"

    区分の並び順 = ["1回", "2回", "3〜5回", "6〜10回", "11回以上"]

    # (区分, 顧客区分) ごとに顧客数と売上を積む
    集計 = {}
    for 顧客 in 顧客一覧:
        区分 = 区分に振り分ける(顧客["contract_count"])
        キー = (区分, 顧客["customer_type"])

        if キー not in 集計:
            集計[キー] = {"customer_count": 0, "revenue": 0, "contract_count": 0}

        集計[キー]["customer_count"] += 1
        集計[キー]["revenue"] += 顧客["revenue"]
        集計[キー]["contract_count"] += 顧客["contract_count"]

    結果 = []
    for 区分 in 区分の並び順:
        for キー, 値 in 集計.items():
            if キー[0] != 区分:
                continue
            結果.append(
                {
                    "repeat_group": 区分,
                    "customer_type": キー[1],
                    "customer_count": 値["customer_count"],
                    "contract_count": 値["contract_count"],
                    "revenue": 値["revenue"],
                }
            )

    return 結果


def get_region_revenue(conn, f):
    """地域別の売上。棒グラフ用。

    粒度: 地域 (1行 = 1地域)
    """
    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT region                        AS region,
               SUM(revenue)                  AS revenue,
               COUNT(*)                      AS contract_count,
               COUNT(DISTINCT customer_name) AS customer_count
        FROM ({サブクエリ})
        GROUP BY region
        ORDER BY revenue DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    売上合計 = 0
    for 行 in 行一覧:
        売上合計 += 行["revenue"]

    for 行 in 行一覧:
        if 売上合計 > 0:
            行["share"] = 行["revenue"] / 売上合計 * 100
        else:
            行["share"] = 0

    return 行一覧
