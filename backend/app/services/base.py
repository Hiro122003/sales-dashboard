"""すべての集計が土台にするSQLの部品。

**契約売上の定義はこのファイルの contract_revenue_subquery() 1か所だけに書く。**
他のサービスはここを呼ぶ。売上の定義を各所に散らさないための決まり。
"""

from .. import filters as F


def rows_to_dicts(カーソル):
    """sqlite3のカーソルを辞書のリストに変換する。"""
    結果 = []
    for 行 in カーソル.fetchall():
        結果.append(dict(行))
    return 結果


def contract_revenue_subquery(f):
    """契約単位の売上を出すサブクエリを (SQL, パラメータ) で返す。

    粒度: 契約 (1行 = 1契約)
    金額: Σ明細計 + 配送料
          ただしカテゴリで絞り込んでいるときは配送料を含めない (filters.py の約束2)。

    カテゴリで絞り込むと、そのカテゴリの明細を1つも持たない契約は
    JOIN によって落ちる。これは意図した挙動 (機材で絞ったら機材の契約だけ見たい)。
    """
    明細条件 = F.item_conditions(f, alias="i")
    契約条件 = F.contract_conditions(f, alias="c", with_date=True)

    # カテゴリ絞り込み中は配送料を売上に足さない。
    # 0 を入れておくことで、呼び出し側は分岐を書かずに shipping_fee 列を使える。
    if f.is_shipping_included():
        配送料の式 = "c.shipping_fee"
    else:
        配送料の式 = "0"

    sql = f"""
        SELECT c.contract_id,
               c.contract_date,
               c.customer_type,
               c.customer_name,
               c.region,
               c.rental_months,
               c.status,
               c.fiscal_year,
               明細.line_total_sum,
               明細.quantity_sum,
               明細.item_count,
               {配送料の式}                        AS shipping_fee,
               明細.line_total_sum + {配送料の式}  AS revenue
        FROM contracts c
        JOIN (
            SELECT i.contract_id,
                   SUM(i.line_total) AS line_total_sum,
                   SUM(i.quantity)   AS quantity_sum,
                   COUNT(*)          AS item_count
            FROM contract_items i
            {明細条件.where_clause()}
            GROUP BY i.contract_id
        ) 明細 ON 明細.contract_id = c.contract_id
        {契約条件.where_clause()}
    """

    # パラメータは ? が出てくる順番に並べる。
    # SQL文の中では 明細のWHERE が先、契約のWHERE が後に出てくる。
    パラメータ = 明細条件.パラメータ + 契約条件.パラメータ

    return sql, パラメータ


def filtered_items_subquery(f):
    """フィルタを通した明細を出すサブクエリを (SQL, パラメータ) で返す。

    粒度: 明細 (1行 = 1明細)
    金額: line_total のみ。**配送料は含めない** (商品・カテゴリ別集計の決まり)。

    商品別・カテゴリ別の集計はこちらを使う。
    """
    明細条件 = F.item_conditions(f, alias="i")
    契約条件 = F.contract_conditions(f, alias="c", with_date=True)

    # 明細側の条件は JOIN 後の WHERE にまとめる (どちらに置いても結果は同じ)
    すべての条件 = F.条件ビルダー()
    すべての条件.条件一覧 = 明細条件.条件一覧 + 契約条件.条件一覧
    すべての条件.パラメータ = 明細条件.パラメータ + 契約条件.パラメータ

    sql = f"""
        SELECT i.item_id,
               i.contract_id,
               i.category,
               i.product_name,
               i.quantity,
               i.monthly_price,
               i.setup_fee,
               i.line_total,
               c.contract_date,
               c.customer_type,
               c.customer_name,
               c.region,
               c.rental_months,
               c.status,
               c.fiscal_year
        FROM contract_items i
        JOIN contracts c ON c.contract_id = i.contract_id
        {すべての条件.where_clause()}
    """

    return sql, すべての条件.パラメータ


def accrual_source(f):
    """按分ベースの集計元を返す。

    monthly_revenue は契約粒度で事前計算してある (1行 = 契約 × 経過月)。
    カテゴリで絞り込むと契約単位の金額をそのまま使えないため、2通りに分かれる。

    ・カテゴリ絞り込みなし
        事前計算した recognized_amount / monthly_amount / initial_amount をそのまま使う。

    ・カテゴリ絞り込みあり
        金額は絞り込んだ明細から計算し直し、monthly_revenue は
        「その契約がどの月に立っているか」のカレンダーとしてだけ使う。
        こうすれば83,335行の展開をやり直さずに済む。
        なおこの場合、配送料は含まれない (契約単位の費目のため)。

    戻り値の辞書:
        from_where   … FROM句からWHERE句まで
        params       … バインドするパラメータ
        monthly_expr … 月額の集計式 (SUM(...) の形)
        initial_expr … 初期費用の集計式
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=False)
    月条件 = F.month_conditions(f, alias="mr")

    if not f.has_category_filter():
        # 契約側の条件と計上月の条件をまとめて WHERE に置く
        条件 = F.条件ビルダー()
        条件.条件一覧 = 契約条件.条件一覧 + 月条件.条件一覧
        条件.パラメータ = 契約条件.パラメータ + 月条件.パラメータ

        from_where = f"""
            FROM monthly_revenue mr
            JOIN contracts c ON c.contract_id = mr.contract_id
            {条件.where_clause()}
        """
        return {
            "from_where": from_where,
            "params": 条件.パラメータ,
            "monthly_expr": "SUM(mr.monthly_amount)",
            "initial_expr": "SUM(mr.initial_amount)",
        }

    # --- ここからカテゴリ絞り込みあり ---
    明細条件 = F.item_conditions(f, alias="i")

    条件 = F.条件ビルダー()
    条件.条件一覧 = 契約条件.条件一覧 + 月条件.条件一覧
    条件.パラメータ = 契約条件.パラメータ + 月条件.パラメータ

    from_where = f"""
        FROM monthly_revenue mr
        JOIN contracts c ON c.contract_id = mr.contract_id
        JOIN (
            SELECT i.contract_id,
                   SUM(i.quantity * i.monthly_price) AS monthly_amount,
                   SUM(i.quantity * i.setup_fee)     AS setup_total
            FROM contract_items i
            {明細条件.where_clause()}
            GROUP BY i.contract_id
        ) cat ON cat.contract_id = mr.contract_id
        {条件.where_clause()}
    """

    # ? の出現順: 明細のWHERE が先、そのあと契約と月の条件
    パラメータ = 明細条件.パラメータ + 条件.パラメータ

    return {
        "from_where": from_where,
        "params": パラメータ,
        "monthly_expr": "SUM(cat.monthly_amount)",
        # 初期費用は契約の初月にだけ立つ
        "initial_expr": "SUM(CASE WHEN mr.elapsed_month = 0 THEN cat.setup_total ELSE 0 END)",
    }
