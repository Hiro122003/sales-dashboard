"""稼働と継続まわりの集計。画面4 (稼働・継続) と /api/utilization/*, /api/status/* が使う。

★延長率を扱うときの最重要の注意★

このデータには打ち切り (censoring) がある。36ヶ月契約は422件すべてが「契約中」で、
データ期間内に1件も終わっていない。延長率0%は「延長しなかった」ではなく「まだ分からない」。

そのため延長率は必ず2つの母集団で出す。

    全契約での延長率      = 延長 / 全契約           … 契約中を分母に含む。まだ結果が出ていない分も数える
    返却済+延長での延長率 = 延長 / (返却済 + 延長)  … 結果が確定した契約だけで見る

前者だけ出すと「契約期間が長いほど延長率が低い」という見かけの相関が出る。
後者で見ると11〜14%でほぼ横ばいになり、相関は消える。
**片方だけを画面に出さないこと。**
"""

from .. import filters as F
from .base import rows_to_dicts

# 稼働台数の集計に使う。monthly_revenue は契約が立っている月の一覧として使える
# (1行 = 契約 × 経過月。契約期間ぶんだけ行がある)


def get_monthly_utilization(conn, f):
    """月ごとの稼働台数と稼働契約数。エリア + 折れ線 (2軸) 用。

    粒度: 月 (1行 = 1ヶ月)

    稼働台数   … その月に貸し出されている台数の合計 (Σ数量)
    稼働契約数 … その月に動いている契約の件数

    monthly_revenue を「その契約がどの月に立っているか」のカレンダーとして使う。
    金額は見ないので、按分の数字とは無関係。
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=False)
    月条件 = F.month_conditions(f, alias="mr")
    明細条件 = F.item_conditions(f, alias="i")

    条件 = F.条件ビルダー()
    条件.条件一覧 = 契約条件.条件一覧 + 月条件.条件一覧 + 明細条件.条件一覧
    条件.パラメータ = 契約条件.パラメータ + 月条件.パラメータ + 明細条件.パラメータ

    sql = f"""
        SELECT mr.month                       AS month,
               SUM(i.quantity)                AS unit_count,
               COUNT(DISTINCT mr.contract_id) AS contract_count
        FROM monthly_revenue mr
        JOIN contracts c      ON c.contract_id = mr.contract_id
        JOIN contract_items i ON i.contract_id = mr.contract_id
        {条件.where_clause()}
        GROUP BY mr.month
        ORDER BY mr.month
    """
    return rows_to_dicts(conn.execute(sql, 条件.パラメータ))


def get_category_utilization(conn, f):
    """カテゴリ別の月ごと稼働台数。積み上げエリア用。

    粒度: 月 × カテゴリ
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=False)
    月条件 = F.month_conditions(f, alias="mr")
    明細条件 = F.item_conditions(f, alias="i")

    条件 = F.条件ビルダー()
    条件.条件一覧 = 契約条件.条件一覧 + 月条件.条件一覧 + 明細条件.条件一覧
    条件.パラメータ = 契約条件.パラメータ + 月条件.パラメータ + 明細条件.パラメータ

    sql = f"""
        SELECT mr.month                       AS month,
               i.category                     AS category,
               SUM(i.quantity)                AS unit_count,
               COUNT(DISTINCT mr.contract_id) AS contract_count
        FROM monthly_revenue mr
        JOIN contracts c      ON c.contract_id = mr.contract_id
        JOIN contract_items i ON i.contract_id = mr.contract_id
        {条件.where_clause()}
        GROUP BY mr.month, i.category
        ORDER BY mr.month, i.category
    """
    return rows_to_dicts(conn.execute(sql, 条件.パラメータ))


def _契約単位のステータス(conn, f):
    """フィルタを通した契約のステータス一覧を取る (内部用)。

    粒度: 契約 (1行 = 1契約)
    金額を使わないので contract_revenue_subquery ではなくこちらを使う。
    ただしカテゴリ絞り込みは効かせる必要があるので EXISTS で絞る。
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=True)
    条件 = F.条件ビルダー()
    条件.条件一覧 = list(契約条件.条件一覧)
    条件.パラメータ = list(契約条件.パラメータ)

    if f.has_category_filter():
        プレースホルダ = ", ".join(["?"] * len(f.category))
        条件.add(
            f"""EXISTS (SELECT 1 FROM contract_items i
                        WHERE i.contract_id = c.contract_id
                          AND i.category IN ({プレースホルダ}))""",
            f.category,
        )

    return 条件


def get_status_summary(conn, f):
    """ステータス構成 (返却済 / 契約中 / 延長)。ドーナツ用。

    粒度: ステータス (1行 = 1ステータス)

    「契約中」の割合を必ず見せる。ここが大きいほど延長率は未確定分を多く含む。
    """
    from .base import contract_revenue_subquery

    サブクエリ, パラメータ = contract_revenue_subquery(f)

    sql = f"""
        SELECT status       AS status,
               COUNT(*)     AS contract_count,
               SUM(revenue) AS revenue
        FROM ({サブクエリ})
        GROUP BY status
        ORDER BY contract_count DESC
    """
    行一覧 = rows_to_dicts(conn.execute(sql, パラメータ))

    契約数合計 = 0
    for 行 in 行一覧:
        契約数合計 += 行["contract_count"]

    for 行 in 行一覧:
        if 契約数合計 > 0:
            行["share"] = 行["contract_count"] / 契約数合計 * 100
        else:
            行["share"] = 0

    return 行一覧


def get_extension_rate(conn, f):
    """契約期間別の延長率。**2つの母集団を必ず両方返す。**

    粒度: 契約期間 (1行 = 1 / 3 / 6 / 12 / 24 / 36 ヶ月)

    返す列:
        rate_all       … 延長 / 全契約           (打ち切りを含む見かけの値)
        rate_settled   … 延長 / (返却済 + 延長)   (結果が確定した契約だけ)
        settled_count  … 返却済 + 延長の件数。0 なら rate_settled は None

    36ヶ月は settled_count が0になる (全件が契約中)。
    このとき rate_settled は None を返す。0% と表示してはいけない。
    """
    条件 = _契約単位のステータス(conn, f)

    sql = f"""
        SELECT c.rental_months                             AS rental_months,
               COUNT(*)                                    AS total_count,
               SUM(CASE WHEN c.status = '契約中' THEN 1 ELSE 0 END) AS active_count,
               SUM(CASE WHEN c.status = '延長'   THEN 1 ELSE 0 END) AS extended_count,
               SUM(CASE WHEN c.status = '返却済' THEN 1 ELSE 0 END) AS returned_count
        FROM contracts c
        {条件.where_clause()}
        GROUP BY c.rental_months
        ORDER BY c.rental_months
    """
    行一覧 = rows_to_dicts(conn.execute(sql, 条件.パラメータ))

    for 行 in 行一覧:
        延長 = 行["extended_count"]
        返却済 = 行["returned_count"]
        確定した件数 = 延長 + 返却済

        行["settled_count"] = 確定した件数

        if 行["total_count"] > 0:
            行["rate_all"] = 延長 / 行["total_count"] * 100
        else:
            行["rate_all"] = None

        # 結果が確定した契約が1件も無ければ延長率は計算できない。
        # 0% ではなく None を返す (「延長しなかった」ではなく「まだ分からない」)
        if 確定した件数 > 0:
            行["rate_settled"] = 延長 / 確定した件数 * 100
        else:
            行["rate_settled"] = None

    return 行一覧


def get_extension_summary(conn, f):
    """延長率の全体値。2つの母集団の数字を並べて返す。

    数字を1つだけ出すと必ず誤読されるので、どちらの母集団かを示す文言も付ける。
    """
    条件 = _契約単位のステータス(conn, f)

    sql = f"""
        SELECT COUNT(*)                                    AS total_count,
               SUM(CASE WHEN c.status = '契約中' THEN 1 ELSE 0 END) AS active_count,
               SUM(CASE WHEN c.status = '延長'   THEN 1 ELSE 0 END) AS extended_count,
               SUM(CASE WHEN c.status = '返却済' THEN 1 ELSE 0 END) AS returned_count
        FROM contracts c
        {条件.where_clause()}
    """
    行 = dict(conn.execute(sql, 条件.パラメータ).fetchone())

    延長 = 行["extended_count"] or 0
    返却済 = 行["returned_count"] or 0
    全体 = 行["total_count"] or 0
    確定した件数 = 延長 + 返却済

    行["settled_count"] = 確定した件数
    行["rate_all"] = 延長 / 全体 * 100 if 全体 > 0 else None
    行["rate_settled"] = 延長 / 確定した件数 * 100 if 確定した件数 > 0 else None

    return 行


def get_extension_by_category(conn, f):
    """契約期間 × カテゴリ の延長率。ヒートマップ用。

    粒度: 契約期間 × カテゴリ

    注意: 1つの契約が複数カテゴリの明細を持つ場合、その契約は各カテゴリで数えられる。
    そのためカテゴリ別の契約数を足すと全契約数を超える。カテゴリ内での比較に使うこと。
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=True)
    明細条件 = F.item_conditions(f, alias="i")

    条件 = F.条件ビルダー()
    条件.条件一覧 = 契約条件.条件一覧 + 明細条件.条件一覧
    条件.パラメータ = 契約条件.パラメータ + 明細条件.パラメータ

    sql = f"""
        SELECT rental_months,
               category,
               COUNT(*)                                  AS total_count,
               SUM(CASE WHEN status = '延長'   THEN 1 ELSE 0 END) AS extended_count,
               SUM(CASE WHEN status = '返却済' THEN 1 ELSE 0 END) AS returned_count,
               SUM(CASE WHEN status = '契約中' THEN 1 ELSE 0 END) AS active_count
        FROM (
            SELECT DISTINCT c.contract_id, c.rental_months, c.status, i.category
            FROM contracts c
            JOIN contract_items i ON i.contract_id = c.contract_id
            {条件.where_clause()}
        )
        GROUP BY rental_months, category
        ORDER BY rental_months, category
    """
    行一覧 = rows_to_dicts(conn.execute(sql, 条件.パラメータ))

    for 行 in 行一覧:
        延長 = 行["extended_count"]
        確定した件数 = 延長 + 行["returned_count"]
        行["settled_count"] = 確定した件数

        行["rate_all"] = 延長 / 行["total_count"] * 100 if 行["total_count"] > 0 else None
        行["rate_settled"] = 延長 / 確定した件数 * 100 if 確定した件数 > 0 else None

    return 行一覧


def get_cohort(conn, f):
    """契約月別コホートの継続状況。ヒートマップ用。

    粒度: 契約月 × 経過月

    その月に始まった契約が、経過月ごとに何件動いているか。
    契約は期間いっぱい動く前提なので、曲線の形は契約期間の構成で決まる。
    残存率 = その経過月に動いている件数 / その月に始まった件数
    """
    契約条件 = F.contract_conditions(f, alias="c", with_date=True)
    条件 = F.条件ビルダー()
    条件.条件一覧 = list(契約条件.条件一覧)
    条件.パラメータ = list(契約条件.パラメータ)

    if f.has_category_filter():
        プレースホルダ = ", ".join(["?"] * len(f.category))
        条件.add(
            f"""EXISTS (SELECT 1 FROM contract_items i
                        WHERE i.contract_id = c.contract_id
                          AND i.category IN ({プレースホルダ}))""",
            f.category,
        )

    sql = f"""
        SELECT substr(c.contract_date, 1, 7)  AS cohort_month,
               mr.elapsed_month               AS elapsed_month,
               COUNT(DISTINCT mr.contract_id) AS contract_count
        FROM monthly_revenue mr
        JOIN contracts c ON c.contract_id = mr.contract_id
        {条件.where_clause()}
        GROUP BY cohort_month, mr.elapsed_month
        ORDER BY cohort_month, mr.elapsed_month
    """
    行一覧 = rows_to_dicts(conn.execute(sql, 条件.パラメータ))

    # コホートごとの初期件数 (経過月0の件数) を控えて残存率を出す
    初期件数 = {}
    for 行 in 行一覧:
        if 行["elapsed_month"] == 0:
            初期件数[行["cohort_month"]] = 行["contract_count"]

    for 行 in 行一覧:
        開始時 = 初期件数.get(行["cohort_month"], 0)
        if 開始時 > 0:
            行["retention"] = 行["contract_count"] / 開始時 * 100
        else:
            行["retention"] = 0

    return 行一覧
