"""集計の検算。notebooks 01/02 で確定した値をそのままテストにしている。

**目的はリファクタで数字が壊れないことを保証すること。**
正解値は .claude/skills/check-aggregation/SKILL.md から引いている。
新しい集計を足したら、ここにもテストを足すこと。
"""

import pytest

from backend.app.filters import Filters
from backend.app.services import customers, meta, products, revenue, utilization

# ---------------------------------------------------------------
# 既知の正解値
# ---------------------------------------------------------------

総売上 = 2_009_825_000
明細計合計 = 1_978_407_900
配送料合計 = 31_417_100

明細数 = 26_531
契約数 = 8_182
顧客数 = 325
按分の行数 = 83_335

# 明細粒度のまま契約金額合計を足すと出てしまう値
粒度ミス時の値 = 8_438_058_800

年度別 = {
    2024: {"契約数": 3_688, "売上": 857_996_400},
    2025: {"契約数": 4_494, "売上": 1_151_828_600},
}

顧客区分別 = {
    "個人": {"顧客数": 307, "契約数": 5_308, "売上": 421_275_100},
    "法人": {"顧客数": 18, "契約数": 2_874, "売上": 1_588_549_900},
}

ステータス別 = {
    "契約中": {"契約数": 2_579, "売上": 1_362_385_500},
    "延長": {"契約数": 675, "売上": 78_550_000},
    "返却済": {"契約数": 4_928, "売上": 568_889_500},
}

カテゴリ別 = {
    "家具": {"明細数": 11_830, "売上": 577_421_800},
    "家電": {"明細数": 11_044, "売上": 486_966_400},
    "機材": {"明細数": 3_657, "売上": 914_019_700},
}

# 契約期間別の内訳 (契約中, 延長, 返却済)
契約期間別の内訳 = {
    1: (0, 106, 696),
    3: (0, 214, 1_665),
    6: (293, 205, 1_404),
    12: (945, 137, 1_081),
    24: (919, 13, 82),
    36: (422, 0, 0),
}

データ期間の開始 = "2024-04"
データ期間の終了 = "2026-03"


# ===============================================================
# 1. 総額 — 粒度ミスの検出
# ===============================================================


def test_総売上(conn, 全データ):
    """粒度ミスがあれば 8,438,058,800 (4.20倍) になる。"""
    結果 = revenue.get_total_revenue(conn, 全データ)

    assert 結果["総売上"] == 総売上
    assert 結果["総売上"] != 粒度ミス時の値


def test_総売上の内訳が明細計と配送料に分かれる(conn, 全データ):
    結果 = revenue.get_total_revenue(conn, 全データ)

    assert 結果["明細計"] == 明細計合計
    assert 結果["配送料"] == 配送料合計
    assert 結果["明細計"] + 結果["配送料"] == 総売上


def test_件数(conn, 全データ):
    結果 = revenue.get_total_revenue(conn, 全データ)

    assert 結果["契約数"] == 契約数
    assert 結果["顧客数"] == 顧客数
    assert 結果["明細数"] == 明細数


def test_明細粒度で合計しても総額は変わらない(conn, 全データ):
    """明細を1行ずつ足しても、契約単位で足しても同じ額になること。

    line_total は明細ごとに独立、shipping_fee は契約に1つ。
    どちらも加算可能な事実なので、どちらの粒度で足しても壊れない。
    """
    明細の合計 = conn.execute("SELECT SUM(line_total) FROM contract_items").fetchone()[0]
    配送料の合計 = conn.execute("SELECT SUM(shipping_fee) FROM contracts").fetchone()[0]

    assert 明細の合計 + 配送料の合計 == 総売上


def test_契約金額合計に相当する列をDBに持っていない(conn):
    """派生列を保持しないという設計を守れているか。

    この列があると「とりあえず合計する」ができてしまい、4.20倍の事故が起きる。
    """
    列一覧 = []
    for 行 in conn.execute("PRAGMA table_info(contracts)").fetchall():
        列一覧.append(行["name"])
    for 行 in conn.execute("PRAGMA table_info(contract_items)").fetchall():
        列一覧.append(行["name"])

    禁止する列名 = ["contract_total", "total_amount", "契約金額合計"]
    for 列名 in 禁止する列名:
        assert 列名 not in 列一覧


# ===============================================================
# 2. 按分 — 契約売上と1円も違わないこと
# ===============================================================


def test_按分の行数(conn):
    件数 = conn.execute("SELECT COUNT(*) FROM monthly_revenue").fetchone()[0]
    assert 件数 == 按分の行数


def test_按分の行数はレンタル期間の合計と一致する(conn):
    """契約1件につき rental_months 行できるはず。"""
    期待 = conn.execute("SELECT SUM(rental_months) FROM contracts").fetchone()[0]
    実際 = conn.execute("SELECT COUNT(*) FROM monthly_revenue").fetchone()[0]

    assert 実際 == 期待


def test_按分の合計が契約売上の合計と一致する(conn, 全データ):
    """★このテストが最重要★ 1円も違ってはいけない。"""
    按分合計 = conn.execute("SELECT SUM(recognized_amount) FROM monthly_revenue").fetchone()[0]
    契約売上 = revenue.get_total_revenue(conn, 全データ)["総売上"]

    assert 按分合計 == 契約売上
    assert 按分合計 == 総売上


def test_按分ベースと契約ベースの月次合計が一致する(conn, 全データ):
    """期間で切らなければ、どちらの基準でも合計は同じになる。"""
    契約ベース = revenue.get_monthly_revenue(conn, 全データ, basis=revenue.BASIS_CONTRACT)
    按分ベース = revenue.get_monthly_revenue(conn, 全データ, basis=revenue.BASIS_ACCRUAL)

    契約ベースの合計 = 0
    for 行 in 契約ベース:
        契約ベースの合計 += 行["revenue"]

    按分ベースの合計 = 0
    for 行 in 按分ベース:
        按分ベースの合計 += 行["revenue"]

    assert 契約ベースの合計 == 按分ベースの合計 == 総売上


def test_按分は契約期間ぶん未来まで伸びる(conn, 全データ):
    """契約ベースは2026-03で終わるが、按分は2029-02まで続く。

    ここを取り違えると「按分ベースにしたら売上が減った」と誤解する。
    """
    契約ベース = revenue.get_monthly_revenue(conn, 全データ, basis=revenue.BASIS_CONTRACT)
    按分ベース = revenue.get_monthly_revenue(conn, 全データ, basis=revenue.BASIS_ACCRUAL)

    assert 契約ベース[-1]["month"] == データ期間の終了
    assert 按分ベース[-1]["month"] == "2029-02"


def test_初期費用は初月にしか立たない(conn):
    初月の合計 = conn.execute(
        "SELECT SUM(initial_amount) FROM monthly_revenue WHERE elapsed_month = 0"
    ).fetchone()[0]
    全体の合計 = conn.execute("SELECT SUM(initial_amount) FROM monthly_revenue").fetchone()[0]

    assert 初月の合計 == 全体の合計


# ===============================================================
# 3. 金額式 — 一致率100%
# ===============================================================


def test_明細計の式の一致率が100パーセント(conn):
    """明細計 = 数量 × 月額単価 × 期間 + 数量 × 取付費単価

    取付費を数量倍しない式だと一致率88.69%にしかならない。
    """
    不一致 = conn.execute(
        """
        SELECT COUNT(*)
        FROM contract_items i
        JOIN contracts c ON c.contract_id = i.contract_id
        WHERE i.line_total <> i.quantity * i.monthly_price * c.rental_months
                            + i.quantity * i.setup_fee
        """
    ).fetchone()[0]

    assert 不一致 == 0


def test_取付費を数量倍しない式では一致しない(conn):
    """誤った式ではズレることを確かめる。テスト自体が効いていることの担保。"""
    不一致 = conn.execute(
        """
        SELECT COUNT(*)
        FROM contract_items i
        JOIN contracts c ON c.contract_id = i.contract_id
        WHERE i.line_total <> i.quantity * i.monthly_price * c.rental_months + i.setup_fee
        """
    ).fetchone()[0]

    assert 不一致 > 0


def test_契約売上は月額合計かける期間たす初期費用と一致する(conn):
    """契約売上 = 月額合計 × rental_months + 初期費用"""
    不一致 = conn.execute(
        """
        SELECT COUNT(*)
        FROM (
            SELECT c.contract_id,
                   SUM(i.line_total) + c.shipping_fee AS 契約売上,
                   SUM(i.quantity * i.monthly_price) * c.rental_months
                     + SUM(i.quantity * i.setup_fee) + c.shipping_fee AS 式から計算
            FROM contracts c
            JOIN contract_items i ON i.contract_id = c.contract_id
            GROUP BY c.contract_id
        )
        WHERE 契約売上 <> 式から計算
        """
    ).fetchone()[0]

    assert 不一致 == 0


# ===============================================================
# 4. 切り口別の集計
# ===============================================================


def test_年度別(conn, 全データ):
    行一覧 = revenue.get_fiscal_summary(conn, 全データ)

    assert len(行一覧) == 2
    for 行 in 行一覧:
        期待 = 年度別[行["fiscal_year"]]
        assert 行["contract_count"] == 期待["契約数"]
        assert 行["revenue"] == 期待["売上"]


def test_年度別の合計が総売上と一致する(conn, 全データ):
    行一覧 = revenue.get_fiscal_summary(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert 合計 == 総売上


def test_顧客区分別(conn, 全データ):
    行一覧 = customers.get_customer_summary(conn, 全データ)

    assert len(行一覧) == 2
    for 行 in 行一覧:
        期待 = 顧客区分別[行["customer_type"]]
        assert 行["customer_count"] == 期待["顧客数"]
        assert 行["contract_count"] == 期待["契約数"]
        assert 行["revenue"] == 期待["売上"]


def test_顧客区分別の顧客数を足すと325になる(conn, 全データ):
    """顧客は複数区分にまたがらない。COUNT と COUNT DISTINCT の取り違え検出。"""
    行一覧 = customers.get_customer_summary(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["customer_count"]

    assert 合計 == 顧客数


def test_ステータス別(conn, 全データ):
    行一覧 = utilization.get_status_summary(conn, 全データ)

    assert len(行一覧) == 3
    for 行 in 行一覧:
        期待 = ステータス別[行["status"]]
        assert 行["contract_count"] == 期待["契約数"]
        assert 行["revenue"] == 期待["売上"]


def test_カテゴリ別(conn, 全データ):
    行一覧 = products.get_category_revenue(conn, 全データ)

    assert len(行一覧) == 3
    for 行 in 行一覧:
        期待 = カテゴリ別[行["category"]]
        assert 行["item_count"] == 期待["明細数"]
        assert 行["revenue"] == 期待["売上"]


def test_カテゴリ別の合計は明細計であり総売上ではない(conn, 全データ):
    """★配送料の混入を検出する★

    カテゴリ別の合計は 1,978,407,900 であって 2,009,825,000 ではない。
    差の 31,417,100 が配送料。ここが総売上と一致したら配送料を混ぜている。
    """
    行一覧 = products.get_category_revenue(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert 合計 == 明細計合計
    assert 合計 != 総売上
    assert 総売上 - 合計 == 配送料合計


def test_機材は明細数14パーセントで売上46パーセント(conn, 全データ):
    """件数と金額で順位が逆転することを守る。"""
    行一覧 = products.get_category_revenue(conn, 全データ)

    機材 = None
    for 行 in 行一覧:
        if 行["category"] == "機材":
            機材 = 行

    assert 機材 is not None
    assert 13.0 < 機材["item_share"] < 15.0
    assert 45.0 < 機材["revenue_share"] < 47.0

    # 売上では機材が1位
    assert 行一覧[0]["category"] == "機材"


def test_機材は法人にしか出てこない(conn, 全データ):
    """データの構造的な事実。個人は家具・家電のみ。"""
    行一覧 = products.get_category_by_customer_type(conn, 全データ)

    個人のカテゴリ = []
    for 行 in 行一覧:
        if 行["customer_type"] == "個人":
            個人のカテゴリ.append(行["category"])

    assert "機材" not in 個人のカテゴリ
    assert sorted(個人のカテゴリ) == ["家具", "家電"]


def test_地域別の合計が総売上と一致する(conn, 全データ):
    行一覧 = customers.get_region_revenue(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert len(行一覧) == 10
    assert 合計 == 総売上


# ===============================================================
# 5. 延長率 — 打ち切り (censoring) の扱い
# ===============================================================


def test_契約期間別のステータス内訳(conn, 全データ):
    行一覧 = utilization.get_extension_rate(conn, 全データ)

    assert len(行一覧) == 6
    for 行 in 行一覧:
        期待 = 契約期間別の内訳[行["rental_months"]]
        assert (行["active_count"], 行["extended_count"], 行["returned_count"]) == 期待


def test_36ヶ月契約は全件が契約中で延長率が計算できない(conn, 全データ):
    """★誤読防止の要★

    36ヶ月契約は422件すべてが契約中。1件も終わっていない。
    「延長率0%」ではなく「まだ分からない」なので None を返すこと。
    """
    行一覧 = utilization.get_extension_rate(conn, 全データ)

    三十六ヶ月 = None
    for 行 in 行一覧:
        if 行["rental_months"] == 36:
            三十六ヶ月 = 行

    assert 三十六ヶ月["active_count"] == 422
    assert 三十六ヶ月["settled_count"] == 0
    assert 三十六ヶ月["rate_settled"] is None
    # 全契約ベースだと 0% という誤解を招く値が出る
    assert 三十六ヶ月["rate_all"] == 0.0


def test_打ち切りを除くと延長率は横ばいになる(conn, 全データ):
    """全契約ベースでは13.2%→0%と下がるが、確定分だけなら11〜14%で横ばい。

    「契約期間が長いほど延長率が低い」が見かけの現象であることを守る。
    """
    行一覧 = utilization.get_extension_rate(conn, 全データ)

    確定分の延長率 = []
    for 行 in 行一覧:
        if 行["rate_settled"] is not None:
            確定分の延長率.append(行["rate_settled"])

    # 36ヶ月を除く5区分すべてが 11〜14% の範囲に収まる
    assert len(確定分の延長率) == 5
    for 延長率 in 確定分の延長率:
        assert 11.0 <= 延長率 <= 14.0

    # 全契約ベースでは 0% まで落ちる区分がある (見かけの相関)
    全契約の延長率 = []
    for 行 in 行一覧:
        全契約の延長率.append(行["rate_all"])

    assert min(全契約の延長率) == 0.0
    assert max(全契約の延長率) > 13.0


def test_延長率の全体値は2つある(conn, 全データ):
    結果 = utilization.get_extension_summary(conn, 全データ)

    assert 結果["total_count"] == 契約数
    assert 結果["extended_count"] == 675
    assert 結果["settled_count"] == 5_603

    assert 結果["rate_all"] == pytest.approx(8.25, abs=0.01)
    assert 結果["rate_settled"] == pytest.approx(12.05, abs=0.01)


# ===============================================================
# 6. 継続収益比率 — どの期間で割るかで変わる
# ===============================================================


def test_継続収益比率は全期間だと94パーセント(conn, 全データ):
    """按分が伸びきる 2029-02 まで含めた場合。"""
    結果 = revenue.get_revenue_composition(conn, 全データ)

    assert 結果["合計"] == 総売上
    assert 結果["初期費用"] == 120_914_700
    assert 結果["継続収益比率"] == pytest.approx(94.0, abs=0.1)
    assert 結果["初期費用比率"] == pytest.approx(6.0, abs=0.1)


def test_継続収益比率はデータ期間内だと89_5パーセント(conn):
    """CLAUDE.md の「継続収益89.5% / 初期費用10.5%」はこちらの数字。

    初期費用の実額は変わらず、分母だけが変わる。
    画面に出すときはどちらの期間かを必ず併記すること。
    """
    データ期間 = Filters(date_from=データ期間の開始, date_to=データ期間の終了)
    結果 = revenue.get_revenue_composition(conn, データ期間)

    assert 結果["初期費用"] == 120_914_700
    assert 結果["継続収益比率"] == pytest.approx(89.5, abs=0.1)
    assert 結果["初期費用比率"] == pytest.approx(10.5, abs=0.1)

    # 全期間より分母が小さいので、比率は必ず初期費用寄りになる
    全期間 = revenue.get_revenue_composition(conn, Filters())
    assert 結果["合計"] < 全期間["合計"]


def test_月次内訳の合計が総売上と一致する(conn, 全データ):
    行一覧 = revenue.get_revenue_breakdown(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["月額"] + 行["初期費用"]

    assert 合計 == 総売上


# ===============================================================
# 7. フィルタ — 絞り込んでも壊れないこと
# ===============================================================


def test_顧客区分で絞ると合計が分割される(conn):
    個人 = revenue.get_total_revenue(conn, Filters(customer_type=["個人"]))
    法人 = revenue.get_total_revenue(conn, Filters(customer_type=["法人"]))

    assert 個人["総売上"] == 顧客区分別["個人"]["売上"]
    assert 法人["総売上"] == 顧客区分別["法人"]["売上"]
    assert 個人["総売上"] + 法人["総売上"] == 総売上


def test_空リストは絞り込みなしを意味する(conn):
    """空リストと未指定が同じ結果になること。None と混在させない約束。"""
    未指定 = revenue.get_total_revenue(conn, Filters())
    空リスト = revenue.get_total_revenue(
        conn, Filters(customer_type=[], category=[], region=[], rental_months=[])
    )

    assert 未指定["総売上"] == 空リスト["総売上"] == 総売上


def test_全選択と絞り込みなしが同じ結果になる(conn):
    全部選ぶ = Filters(customer_type=["個人", "法人"], region=[])
    assert revenue.get_total_revenue(conn, 全部選ぶ)["総売上"] == 総売上


def test_カテゴリで絞ると配送料が外れる(conn):
    """★配送料は契約単位の費目なのでカテゴリ別集計に含めない★

    カテゴリを絞った時点で「商品別の集計」になるため、配送料は落とす。
    落としていることを画面に伝えられるよう、フラグも一緒に返す。
    """
    機材 = revenue.get_total_revenue(conn, Filters(category=["機材"]))

    assert 機材["配送料を含む"] is False
    assert 機材["配送料"] == 0
    assert 機材["総売上"] == カテゴリ別["機材"]["売上"]


def test_カテゴリを3つとも選んでも配送料は含まれない(conn):
    """全カテゴリを選んでも「カテゴリで見ている」ことに変わりはない。

    合計は明細計 (19.78億) であって総売上 (20.1億) ではない。
    """
    全カテゴリ = Filters(category=["家具", "家電", "機材"])
    結果 = revenue.get_total_revenue(conn, 全カテゴリ)

    assert 結果["配送料を含む"] is False
    assert 結果["総売上"] == 明細計合計
    assert 結果["契約数"] == 契約数


def test_カテゴリ絞り込み中の按分も配送料を含まない(conn):
    """按分ベースでも同じルールが効くこと。

    事前計算した monthly_revenue をそのまま使うと配送料が混ざるので、
    カテゴリ絞り込み中は明細から計算し直している。その動作の確認。
    """
    全カテゴリ = Filters(category=["家具", "家電", "機材"])
    行一覧 = revenue.get_monthly_revenue(conn, 全カテゴリ, basis=revenue.BASIS_ACCRUAL)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert 合計 == 明細計合計


def test_カテゴリ別の按分を足すと明細計になる(conn):
    カテゴリごとの合計 = 0
    for カテゴリ名 in ["家具", "家電", "機材"]:
        行一覧 = revenue.get_monthly_revenue(
            conn, Filters(category=[カテゴリ名]), basis=revenue.BASIS_ACCRUAL
        )
        for 行 in 行一覧:
            カテゴリごとの合計 += 行["revenue"]

    assert カテゴリごとの合計 == 明細計合計


def test_期間で絞ると契約ベースと按分ベースで意味が変わる(conn):
    """同じ期間指定でも当たる列が違う。

    契約ベース … 契約日で絞る    → その期間に受注した契約の総額
    按分ベース … 計上月で絞る    → その期間に計上される額 (未来の分は入らない)
    """
    データ期間 = Filters(date_from=データ期間の開始, date_to=データ期間の終了)

    契約ベース = revenue.get_monthly_revenue(conn, データ期間, basis=revenue.BASIS_CONTRACT)
    按分ベース = revenue.get_monthly_revenue(conn, データ期間, basis=revenue.BASIS_ACCRUAL)

    契約ベースの合計 = 0
    for 行 in 契約ベース:
        契約ベースの合計 += 行["revenue"]

    按分ベースの合計 = 0
    for 行 in 按分ベース:
        按分ベースの合計 += 行["revenue"]

    # 契約日は全件この期間内なので、契約ベースは総額のまま
    assert 契約ベースの合計 == 総売上
    # 按分は2026-04以降にずれ込む分が落ちるので必ず小さくなる
    assert 按分ベースの合計 < 総売上
    assert 按分ベースの合計 == 1_148_808_800


def test_年度で絞った合計が年度別集計と一致する(conn):
    FY2025 = Filters(date_from="2025-04", date_to="2026-03")
    結果 = revenue.get_total_revenue(conn, FY2025)

    assert 結果["総売上"] == 年度別[2025]["売上"]
    assert 結果["契約数"] == 年度別[2025]["契約数"]


def test_契約期間で絞れる(conn):
    結果 = revenue.get_total_revenue(conn, Filters(rental_months=[36]))
    assert 結果["契約数"] == 422


def test_該当0件でも落ちない(conn):
    """存在しない条件を指定してもエラーにならず0を返すこと。"""
    ありえない条件 = Filters(customer_type=["個人"], category=["機材"])
    結果 = revenue.get_total_revenue(conn, ありえない条件)

    assert 結果["契約数"] == 0
    assert 結果["総売上"] == 0


def test_地域で絞ると契約数が減る(conn):
    東京 = revenue.get_total_revenue(conn, Filters(region=["東京都"]))

    assert 0 < 東京["契約数"] < 契約数
    assert 0 < 東京["総売上"] < 総売上


# ===============================================================
# 8. ABC分析・集中度
# ===============================================================


def test_ABC分析の合計が明細計と一致する(conn, 全データ):
    行一覧 = products.get_abc(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert len(行一覧) == 22
    assert 合計 == 明細計合計


def test_ABC分析の累積構成比は100で終わる(conn, 全データ):
    行一覧 = products.get_abc(conn, 全データ)

    assert 行一覧[0]["rank"] == 1
    assert 行一覧[-1]["cumulative_share"] == pytest.approx(100.0, abs=0.001)

    # 売上の多い順に並んでいること
    前の売上 = None
    for 行 in 行一覧:
        if 前の売上 is not None:
            assert 行["revenue"] <= 前の売上
        前の売上 = 行["revenue"]


def test_ABCランクが順番に並ぶ(conn, 全データ):
    """A のあとに B、B のあとに C。途中で戻らないこと。"""
    行一覧 = products.get_abc(conn, 全データ)

    ランクの並び = []
    for 行 in 行一覧:
        if not ランクの並び or ランクの並び[-1] != 行["abc"]:
            ランクの並び.append(行["abc"])

    assert ランクの並び == ["A", "B", "C"]


def test_上位10顧客で売上の69_9パーセントを占める(conn, 全データ):
    """極端な集中があることを守る。"""
    カーブ = customers.get_concentration(conn, 全データ)

    assert len(カーブ) == 顧客数
    assert カーブ[9]["revenue_share"] == pytest.approx(69.9, abs=0.1)
    assert カーブ[-1]["revenue_share"] == pytest.approx(100.0, abs=0.001)


def test_法人18社で売上の79パーセントを占める(conn, 全データ):
    法人の売上 = 顧客区分別["法人"]["売上"]
    assert 法人の売上 / 総売上 * 100 == pytest.approx(79.0, abs=0.5)


def test_上位顧客の件数指定が効く(conn, 全データ):
    上位5件 = customers.get_top_customers(conn, 全データ, n=5)
    全件 = customers.get_top_customers(conn, 全データ, n=None)

    assert len(上位5件) == 5
    assert len(全件) == 顧客数
    assert 上位5件[0]["rank"] == 1
    # 上位n件に切っても構成比は全体に対する値であること
    assert 上位5件[0]["share"] < 100


def test_リピート区分の顧客数を足すと325になる(conn, 全データ):
    行一覧 = customers.get_repeat(conn, 全データ)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["customer_count"]

    assert 合計 == 顧客数


# ===============================================================
# 9. 稼働
# ===============================================================


def test_稼働台数の月が按分の月と揃う(conn, 全データ):
    行一覧 = utilization.get_monthly_utilization(conn, 全データ)

    assert 行一覧[0]["month"] == データ期間の開始
    assert 行一覧[-1]["month"] == "2029-02"


def test_稼働契約数は契約数を超えない(conn, 全データ):
    行一覧 = utilization.get_monthly_utilization(conn, 全データ)

    for 行 in 行一覧:
        assert 行["contract_count"] <= 契約数
        assert 行["unit_count"] > 0


def test_カテゴリ別稼働台数の合計が全体と一致する(conn, 全データ):
    全体 = utilization.get_monthly_utilization(conn, 全データ)
    カテゴリ別の行 = utilization.get_category_utilization(conn, 全データ)

    月ごとの合計 = {}
    for 行 in カテゴリ別の行:
        月 = 行["month"]
        月ごとの合計[月] = 月ごとの合計.get(月, 0) + 行["unit_count"]

    for 行 in 全体:
        assert 月ごとの合計[行["month"]] == 行["unit_count"]


def test_コホートの経過月0が契約数と一致する(conn, 全データ):
    行一覧 = utilization.get_cohort(conn, 全データ)

    経過月0の合計 = 0
    for 行 in 行一覧:
        if 行["elapsed_month"] == 0:
            経過月0の合計 += 行["contract_count"]
            assert 行["retention"] == 100.0

    assert 経過月0の合計 == 契約数


# ===============================================================
# 10. フィルタの選択肢
# ===============================================================


def test_フィルタの選択肢(conn):
    選択肢 = meta.get_filter_options(conn)

    assert 選択肢["customer_type"] == ["個人", "法人"]
    assert 選択肢["category"] == ["家具", "家電", "機材"]
    assert len(選択肢["region"]) == 10
    assert 選択肢["rental_months"] == [1, 3, 6, 12, 24, 36]
    assert 選択肢["date_min"] == データ期間の開始
    assert 選択肢["date_max"] == データ期間の終了
    # 按分は契約期間ぶん先まで伸びる
    assert 選択肢["accrual_month_max"] == "2029-02"


def test_データ最終更新が取れる(conn):
    結果 = meta.get_last_updated(conn)

    assert 結果 is not None
    assert 結果["item_count"] == 明細数
    assert 結果["total_revenue"] == 総売上


# ===============================================================
# 11. 複合フィルタ — 独立に書いたSQLと突き合わせる
#
# フィルタを組み合わせるとWHERE句とパラメータの数が増える。
# バインドの順番がずれると「エラーは出ないが数字だけ違う」という
# 一番たちの悪いバグになるため、別の書き方で出した値と照合する。
# ===============================================================


def test_複合フィルタが独立に書いたSQLと一致する(conn):
    条件 = Filters(
        date_from="2025-04",
        date_to="2025-09",
        customer_type=["法人"],
        category=["機材"],
        region=["東京都", "大阪府"],
        rental_months=[12, 24],
    )
    結果 = revenue.get_total_revenue(conn, 条件)

    # services を通さず、素直に書き下したSQLで同じ条件を再現する
    期待 = conn.execute(
        """
        SELECT COALESCE(SUM(i.line_total), 0)     AS 売上,
               COUNT(DISTINCT i.contract_id)      AS 契約数,
               COUNT(*)                           AS 明細数
        FROM contract_items i
        JOIN contracts c ON c.contract_id = i.contract_id
        WHERE i.category = '機材'
          AND c.customer_type = '法人'
          AND c.region IN ('東京都', '大阪府')
          AND c.rental_months IN (12, 24)
          AND substr(c.contract_date, 1, 7) >= '2025-04'
          AND substr(c.contract_date, 1, 7) <= '2025-09'
        """
    ).fetchone()

    # 0件だとテストとして意味が無いので、データがあることも確かめる
    assert 期待["契約数"] > 0
    assert 結果["契約数"] == 期待["契約数"]
    assert 結果["明細数"] == 期待["明細数"]
    # カテゴリ絞り込み中なので配送料は入らない
    assert 結果["総売上"] == 期待["売上"]
    assert 結果["配送料"] == 0


def test_複合フィルタでカテゴリを外すと配送料が入る(conn):
    条件 = Filters(
        date_from="2025-04",
        date_to="2025-09",
        customer_type=["法人"],
        region=["東京都", "大阪府"],
        rental_months=[12, 24],
    )
    結果 = revenue.get_total_revenue(conn, 条件)

    期待 = conn.execute(
        """
        SELECT COALESCE(SUM(明細.計), 0) + COALESCE(SUM(c.shipping_fee), 0) AS 売上,
               COUNT(*) AS 契約数
        FROM contracts c
        JOIN (SELECT contract_id, SUM(line_total) AS 計
              FROM contract_items GROUP BY contract_id) 明細
          ON 明細.contract_id = c.contract_id
        WHERE c.customer_type = '法人'
          AND c.region IN ('東京都', '大阪府')
          AND c.rental_months IN (12, 24)
          AND substr(c.contract_date, 1, 7) >= '2025-04'
          AND substr(c.contract_date, 1, 7) <= '2025-09'
        """
    ).fetchone()

    assert 期待["契約数"] > 0
    assert 結果["契約数"] == 期待["契約数"]
    assert 結果["総売上"] == 期待["売上"]
    assert 結果["配送料"] > 0


def test_按分の複合フィルタが独立に書いたSQLと一致する(conn):
    """按分ベースのカテゴリ分岐は、明細・契約・計上月の3種類のパラメータを使う。

    バインド順がずれやすい箇所なので個別に照合する。
    """
    条件 = Filters(
        date_from="2025-04",
        date_to="2025-09",
        customer_type=["法人"],
        category=["機材"],
        rental_months=[12, 24],
    )
    行一覧 = revenue.get_monthly_revenue(conn, 条件, basis=revenue.BASIS_ACCRUAL)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    期待 = conn.execute(
        """
        SELECT COALESCE(SUM(cat.月額), 0)
             + COALESCE(SUM(CASE WHEN mr.elapsed_month = 0 THEN cat.取付費 ELSE 0 END), 0) AS 売上
        FROM monthly_revenue mr
        JOIN contracts c ON c.contract_id = mr.contract_id
        JOIN (SELECT contract_id,
                     SUM(quantity * monthly_price) AS 月額,
                     SUM(quantity * setup_fee)     AS 取付費
              FROM contract_items
              WHERE category = '機材'
              GROUP BY contract_id) cat
          ON cat.contract_id = mr.contract_id
        WHERE c.customer_type = '法人'
          AND c.rental_months IN (12, 24)
          AND mr.month >= '2025-04'
          AND mr.month <= '2025-09'
        """
    ).fetchone()

    assert 期待["売上"] > 0
    assert 合計 == 期待["売上"]


def test_按分の期間フィルタは契約日ではなく計上月に当たる(conn):
    """2026-04以降には契約が1件も無いが、按分は立っている。

    ここで0件になったら、期間フィルタを契約日に当ててしまっている。
    """
    契約日で見た場合 = revenue.get_total_revenue(conn, Filters(date_from="2026-04"))
    assert 契約日で見た場合["契約数"] == 0

    按分で見た場合 = revenue.get_monthly_revenue(
        conn, Filters(date_from="2026-04"), basis=revenue.BASIS_ACCRUAL
    )
    合計 = 0
    for 行 in 按分で見た場合:
        合計 += 行["revenue"]

    assert 合計 > 0
    # 契約日ベースの総額から、データ期間内に計上された分を引いた残り
    assert 合計 == 総売上 - 1_148_808_800


def test_稼働台数の複合フィルタが独立に書いたSQLと一致する(conn):
    条件 = Filters(
        date_from="2025-04",
        date_to="2025-09",
        customer_type=["法人"],
        category=["機材"],
    )
    行一覧 = utilization.get_monthly_utilization(conn, 条件)

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["unit_count"]

    期待 = conn.execute(
        """
        SELECT SUM(i.quantity) AS 台数
        FROM monthly_revenue mr
        JOIN contracts c      ON c.contract_id = mr.contract_id
        JOIN contract_items i ON i.contract_id = mr.contract_id
        WHERE c.customer_type = '法人'
          AND i.category = '機材'
          AND mr.month >= '2025-04'
          AND mr.month <= '2025-09'
        """
    ).fetchone()

    assert 期待["台数"] > 0
    assert 合計 == 期待["台数"]


def test_延長率の複合フィルタが独立に書いたSQLと一致する(conn):
    """延長率はカテゴリ絞り込みを EXISTS で効かせている。その照合。"""
    条件 = Filters(customer_type=["法人"], category=["機材"], rental_months=[12])
    行一覧 = utilization.get_extension_rate(conn, 条件)

    assert len(行一覧) == 1
    実際 = 行一覧[0]

    期待 = conn.execute(
        """
        SELECT COUNT(*) AS 全体,
               SUM(CASE WHEN status = '延長' THEN 1 ELSE 0 END) AS 延長
        FROM contracts c
        WHERE c.customer_type = '法人'
          AND c.rental_months = 12
          AND EXISTS (SELECT 1 FROM contract_items i
                      WHERE i.contract_id = c.contract_id AND i.category = '機材')
        """
    ).fetchone()

    assert 期待["全体"] > 0
    assert 実際["total_count"] == 期待["全体"]
    assert 実際["extended_count"] == 期待["延長"]


def test_フィルタの順序を変えても結果は同じ(conn):
    """リストの並び順が結果に影響しないこと。"""
    条件A = Filters(customer_type=["個人", "法人"], region=["東京都", "大阪府"])
    条件B = Filters(customer_type=["法人", "個人"], region=["大阪府", "東京都"])

    assert (
        revenue.get_total_revenue(conn, 条件A)["総売上"]
        == revenue.get_total_revenue(conn, 条件B)["総売上"]
    )


def test_辞書からフィルタを作れる(conn):
    """dcc.Store の辞書がそのまま渡ってくる形を想定した確認。"""
    from backend.app.filters import Filters as F

    保存された状態 = {
        "date_from": "2025-04",
        "date_to": "2026-03",
        "basis": "accrual",
        "customer_type": ["法人"],
        "category": [],
        "region": [],
        "rental_months": [],
    }
    条件 = F.from_dict(保存された状態)

    assert 条件.customer_type == ["法人"]
    assert 条件.is_shipping_included() is True
    assert 条件.is_empty() is False

    # キーが欠けていても、None が入っていても落ちないこと
    assert F.from_dict({}).is_empty() is True
    assert F.from_dict(None).is_empty() is True
    assert F.from_dict({"category": None}).category == []
