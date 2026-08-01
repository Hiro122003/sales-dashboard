"""商品まわりの集計。画面2 (商品分析) と /api/products/* が使う。

**このファイルの集計はすべて line_total だけを使い、配送料を含めない。**
配送料は契約単位の費目で、商品やカテゴリには紐づかないため
(按分もしない。元データに無い情報を作ることになる)。

そのため商品別・カテゴリ別の売上をすべて足しても総売上には届かない。
差の 31,417,100円 が配送料。これはバグではない。
"""

from .base import filtered_items_subquery, rows_to_dicts

# ABC分析の区切り。累積構成比がこの値までをそのランクとする
ABC_A_THRESHOLD = 80.0
ABC_B_THRESHOLD = 95.0


def get_category_revenue(conn, f):
    """カテゴリ別の売上・明細数・数量。ドーナツグラフ用。

    粒度: カテゴリ (1行 = 1カテゴリ)
    金額: line_total のみ
    """
    サブクエリ, パラメータ = filtered_items_subquery(f)

    sql = f"""
        SELECT category                      AS category,
               SUM(line_total)               AS revenue,
               COUNT(*)                      AS item_count,
               SUM(quantity)                 AS quantity,
               COUNT(DISTINCT contract_id)   AS contract_count
        FROM ({サブクエリ})
        GROUP BY category
        ORDER BY revenue DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    # 構成比を足す。件数と金額で順位が逆転することを見せたいので両方出す
    売上合計 = 0
    明細数合計 = 0
    for 行 in 行一覧:
        売上合計 += 行["revenue"]
        明細数合計 += 行["item_count"]

    for 行 in 行一覧:
        if 売上合計 > 0:
            行["revenue_share"] = 行["revenue"] / 売上合計 * 100
        else:
            行["revenue_share"] = 0
        if 明細数合計 > 0:
            行["item_share"] = 行["item_count"] / 明細数合計 * 100
        else:
            行["item_share"] = 0

    return 行一覧


def get_abc(conn, f):
    """商品別のABC分析。パレート図用。

    粒度: 商品 (1行 = 1商品)
    金額: line_total のみ

    売上の多い順に並べ、累積構成比が80%までをA、95%までをB、残りをCとする。
    """
    サブクエリ, パラメータ = filtered_items_subquery(f)

    sql = f"""
        SELECT product_name                  AS product_name,
               category                      AS category,
               SUM(line_total)               AS revenue,
               SUM(quantity)                 AS quantity,
               COUNT(*)                      AS item_count,
               COUNT(DISTINCT contract_id)   AS contract_count
        FROM ({サブクエリ})
        GROUP BY product_name, category
        ORDER BY revenue DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    売上合計 = 0
    for 行 in 行一覧:
        売上合計 += 行["revenue"]

    # 上から順に累積していってランクを付ける
    累積 = 0
    順位 = 0
    for 行 in 行一覧:
        順位 += 1
        累積 += 行["revenue"]

        行["rank"] = 順位
        if 売上合計 > 0:
            行["share"] = 行["revenue"] / 売上合計 * 100
            行["cumulative_share"] = 累積 / 売上合計 * 100
        else:
            行["share"] = 0
            行["cumulative_share"] = 0

        if 行["cumulative_share"] <= ABC_A_THRESHOLD:
            行["abc"] = "A"
        elif 行["cumulative_share"] <= ABC_B_THRESHOLD:
            行["abc"] = "B"
        else:
            行["abc"] = "C"

    return 行一覧


def get_category_by_customer_type(conn, f):
    """顧客区分 × カテゴリ の売上。積み上げ棒グラフ用。

    粒度: 顧客区分 × カテゴリ
    金額: line_total のみ

    機材は法人にしか現れず、個人は家具・家電だけになる。
    データの構造上そうなっているので、欠けている組み合わせは正常。
    """
    サブクエリ, パラメータ = filtered_items_subquery(f)

    sql = f"""
        SELECT customer_type  AS customer_type,
               category       AS category,
               SUM(line_total) AS revenue,
               COUNT(*)        AS item_count,
               SUM(quantity)   AS quantity
        FROM ({サブクエリ})
        GROUP BY customer_type, category
        ORDER BY customer_type, category
    """
    return rows_to_dicts(conn.execute(sql, パラメータ))


def get_product_scatter(conn, f):
    """商品別の売上 × 数量。バブルの大きさに明細数を使う散布図用。

    粒度: 商品 (1行 = 1商品)
    """
    サブクエリ, パラメータ = filtered_items_subquery(f)

    sql = f"""
        SELECT product_name    AS product_name,
               category        AS category,
               SUM(line_total) AS revenue,
               SUM(quantity)   AS quantity,
               COUNT(*)        AS item_count,
               AVG(monthly_price) AS avg_monthly_price
        FROM ({サブクエリ})
        GROUP BY product_name, category
        ORDER BY revenue DESC
    """
    return rows_to_dicts(conn.execute(sql, パラメータ))


def get_product_monthly(conn, f):
    """商品 × 月 の売上。ヒートマップ用。

    粒度: 商品 × 月
    契約ベース (契約日の月に計上)。
    """
    サブクエリ, パラメータ = filtered_items_subquery(f)

    sql = f"""
        SELECT product_name                AS product_name,
               category                    AS category,
               substr(contract_date, 1, 7) AS month,
               SUM(line_total)             AS revenue,
               SUM(quantity)               AS quantity
        FROM ({サブクエリ})
        GROUP BY product_name, month
        ORDER BY product_name, month
    """
    return rows_to_dicts(conn.execute(sql, パラメータ))


def get_product_master(conn):
    """商品マスタをそのまま返す。フィルタの選択肢や参考表示に使う。"""
    sql = """
        SELECT category, product_name, monthly_min, monthly_max, setup_min, setup_max
        FROM products
        ORDER BY category, product_name
    """
    return rows_to_dicts(conn.execute(sql))
