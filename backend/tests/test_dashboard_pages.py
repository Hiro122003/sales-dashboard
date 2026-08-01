"""画面2〜4 (商品・顧客・稼働) のグラフのテスト。

図が「描ける」だけでなく、**誤読を防ぐための作りが壊れていないか**を見る。
    ・延長率は2系列そろっているか
    ・確定分が0件のとき、0%の棒ではなく「未確定」と出るか
    ・色が theme の辞書から引かれているか
"""

import pandas as pd
import plotly.graph_objects as go
import pytest

from backend.app.config import DB_PATH
from backend.app.db import get_connection
from backend.app.dashboard import theme
from backend.app.dashboard.figures import customers as customers_figures
from backend.app.dashboard.figures import products as products_figures
from backend.app.dashboard.figures import utilization as utilization_figures
from backend.app.filters import Filters
from backend.app.services import customers as customers_service
from backend.app.services import products as products_service
from backend.app.services import utilization as utilization_service


@pytest.fixture(scope="module")
def データ():
    conn = get_connection(DB_PATH)
    try:
        f = Filters()
        中身 = {
            "abc": pd.DataFrame(products_service.get_abc(conn, f)),
            "カテゴリ": pd.DataFrame(products_service.get_category_revenue(conn, f)),
            "区分カテゴリ": pd.DataFrame(products_service.get_category_by_customer_type(conn, f)),
            "散布": pd.DataFrame(products_service.get_product_scatter(conn, f)),
            "商品月次": pd.DataFrame(products_service.get_product_monthly(conn, f)),
            "顧客区分": pd.DataFrame(customers_service.get_customer_summary(conn, f)),
            "集中度": pd.DataFrame(customers_service.get_concentration(conn, f)),
            "リピート": pd.DataFrame(customers_service.get_repeat(conn, f)),
            "地域": pd.DataFrame(customers_service.get_region_revenue(conn, f)),
            "全顧客": pd.DataFrame(customers_service.get_top_customers(conn, f, n=None)),
            "稼働": pd.DataFrame(utilization_service.get_monthly_utilization(conn, f)),
            "カテゴリ稼働": pd.DataFrame(utilization_service.get_category_utilization(conn, f)),
            "延長率": pd.DataFrame(utilization_service.get_extension_rate(conn, f)),
            "ステータス": pd.DataFrame(utilization_service.get_status_summary(conn, f)),
            "期間カテゴリ": pd.DataFrame(utilization_service.get_extension_by_category(conn, f)),
            "コホート": pd.DataFrame(utilization_service.get_cohort(conn, f)),
        }
    finally:
        conn.close()
    return 中身


# ---------------------------------------------------------------
# 画面2: 商品分析
# ---------------------------------------------------------------


def test_ABC分析は棒と累積線を持つ(データ):
    fig = products_figures.ABC分析(データ["abc"])

    assert len(fig.data) == 2
    assert fig.data[0].type == "bar"
    assert fig.data[1].yaxis == "y2"  # 累積構成比は右軸
    assert len(fig.data[0].x) == 22


def test_ABC分析の棒はランクの色になっている(データ):
    fig = products_figures.ABC分析(データ["abc"])

    使われた色 = set(fig.data[0].marker.color)
    許される色 = set(theme.ABC_COLORS.values())

    assert 使われた色.issubset(許される色)


def test_カテゴリ別ドーナツは3カテゴリ(データ):
    fig = products_figures.カテゴリ別売上構成(データ["カテゴリ"])

    assert fig.data[0].type == "pie"
    assert len(fig.data[0].labels) == 3
    # 中央の合計は明細計 (配送料を含まない)
    assert "19.78億円" in fig.layout.annotations[0].text


def test_カテゴリの色が辞書どおり(データ):
    fig = products_figures.カテゴリ別売上構成(データ["カテゴリ"])

    for ラベル, 色 in zip(fig.data[0].labels, fig.data[0].marker.colors):
        assert 色 == theme.CATEGORY_COLORS[ラベル]


def test_顧客区分別カテゴリは機材が法人だけ(データ):
    fig = products_figures.顧客区分とカテゴリ(データ["区分カテゴリ"])

    機材の系列 = None
    for 系列 in fig.data:
        if 系列.name == "機材":
            機材の系列 = 系列

    assert 機材の系列 is not None
    assert list(機材の系列.x) == ["法人"]


def test_商品散布図はカテゴリごとに系列が分かれる(データ):
    fig = products_figures.商品の売上と数量(データ["散布"])

    名前一覧 = []
    for 系列 in fig.data:
        名前一覧.append(系列.name)

    assert sorted(名前一覧) == ["家具", "家電", "機材"]


def test_カテゴリ別稼働台数は積み上げ(データ):
    fig = products_figures.カテゴリ別の稼働台数(データ["カテゴリ稼働"])

    for 系列 in fig.data:
        assert 系列.stackgroup == "稼働台数"


def test_商品ヒートマップは22商品(データ):
    fig = products_figures.商品と月のヒートマップ(データ["商品月次"])

    assert fig.data[0].type == "heatmap"
    assert len(fig.data[0].y) == 22


# ---------------------------------------------------------------
# 画面3: 顧客分析
# ---------------------------------------------------------------


def test_顧客区分別は3枚並ぶ(データ):
    fig = customers_figures.顧客区分別の3指標(データ["顧客区分"])

    # 売上・顧客数・LTV で3系列
    assert len(fig.data) == 3


def test_集中度カーブは対角線を持つ(データ):
    """均等な場合の線が無いと「偏っている」ことが伝わらない。"""
    fig = customers_figures.売上集中度カーブ(データ["集中度"])

    assert len(fig.data) == 2
    assert list(fig.data[0].x) == [0, 100]
    assert list(fig.data[0].y) == [0, 100]
    # 実際のカーブは325顧客ぶん
    assert len(fig.data[1].x) == 325


def test_リピートは顧客区分で色分けされる(データ):
    fig = customers_figures.リピート回数別の顧客数(データ["リピート"])

    for 系列 in fig.data:
        assert 系列.marker.color == theme.CUSTOMER_COLORS[系列.name]

    assert fig.layout.barmode == "group"


def test_地域別は10地域(データ):
    fig = customers_figures.地域別売上(データ["地域"])

    assert len(fig.data[0].x) == 10


def test_顧客セグメントは全顧客を描く(データ):
    fig = customers_figures.顧客セグメント(データ["全顧客"])

    点の合計 = 0
    for 系列 in fig.data:
        点の合計 += len(系列.x)

    assert 点の合計 == 325


# ---------------------------------------------------------------
# 画面4: 稼働・継続 — 打ち切りの扱い
# ---------------------------------------------------------------


def test_稼働推移は2軸(データ):
    fig = utilization_figures.稼働台数の推移(データ["稼働"])

    assert len(fig.data) == 2
    assert fig.data[1].yaxis == "y2"


def test_延長率は必ず2系列描く(データ):
    """★片方だけ出すと誤読を招く★"""
    fig = utilization_figures.契約期間別の延長率(データ["延長率"])

    assert len(fig.data) == 2
    assert "全契約" in fig.data[0].name
    assert "返却済" in fig.data[1].name
    assert fig.layout.barmode == "group"


def test_延長率の36ヶ月は未確定と注記される(データ):
    """★棒が無いことを「0%」と読ませない★

    36ヶ月は422件すべてが契約中で、確定した契約が1件も無い。
    """
    fig = utilization_figures.契約期間別の延長率(データ["延長率"])

    注記 = []
    for 注 in fig.layout.annotations:
        注記.append(注.text)

    assert len(注記) == 1
    assert "未確定" in 注記[0]
    # 件数が小数で出ていないこと (iterrows の型そろえで 422.0 になりやすい)
    assert "422件" in 注記[0]
    assert "422.0" not in 注記[0]


def test_確定分の延長率は36ヶ月だけ欠ける(データ):
    fig = utilization_figures.契約期間別の延長率(データ["延長率"])

    確定分 = list(fig.data[1].y)

    # 36ヶ月 (最後) だけ値が無い
    assert pd.isna(確定分[-1])
    for 値 in 確定分[:-1]:
        assert 11.0 <= 値 <= 14.0


def test_ステータス構成の色が辞書どおり(データ):
    fig = utilization_figures.ステータス構成(データ["ステータス"])

    for ラベル, 色 in zip(fig.data[0].labels, fig.data[0].marker.colors):
        assert 色 == theme.STATUS_COLORS[ラベル]

    assert "8,182件" in fig.layout.annotations[0].text


def test_期間カテゴリ別の延長率は確定分で描く(データ):
    """全契約ベースだと打ち切りの影響で右へ行くほど薄くなるだけの図になる。"""
    fig = utilization_figures.契約期間とカテゴリの延長率(データ["期間カテゴリ"])

    assert fig.data[0].type == "heatmap"
    assert "返却済 + 延長" in fig.layout.title.text
    assert len(fig.data[0].y) == 3  # 3カテゴリ


def test_コホートヒートマップ(データ):
    fig = utilization_figures.コホートの継続状況(データ["コホート"])

    assert fig.data[0].type == "heatmap"
    assert fig.data[0].zmin == 0
    assert fig.data[0].zmax == 100
    # 経過月は24ヶ月ぶんに切っている
    assert len(fig.data[0].x) <= 24


# ---------------------------------------------------------------
# 共通
# ---------------------------------------------------------------


def test_画面2から4の図もすべて共通レイアウトを通っている(データ):
    図一覧 = [
        products_figures.ABC分析(データ["abc"]),
        products_figures.カテゴリ別売上構成(データ["カテゴリ"]),
        products_figures.顧客区分とカテゴリ(データ["区分カテゴリ"]),
        products_figures.商品の売上と数量(データ["散布"]),
        products_figures.カテゴリ別の稼働台数(データ["カテゴリ稼働"]),
        products_figures.商品と月のヒートマップ(データ["商品月次"]),
        customers_figures.顧客区分別の3指標(データ["顧客区分"]),
        customers_figures.売上集中度カーブ(データ["集中度"]),
        customers_figures.リピート回数別の顧客数(データ["リピート"]),
        customers_figures.地域別売上(データ["地域"]),
        customers_figures.顧客セグメント(データ["全顧客"]),
        utilization_figures.稼働台数の推移(データ["稼働"]),
        utilization_figures.契約期間別の延長率(データ["延長率"]),
        utilization_figures.ステータス構成(データ["ステータス"]),
        utilization_figures.契約期間とカテゴリの延長率(データ["期間カテゴリ"]),
        utilization_figures.コホートの継続状況(データ["コホート"]),
    ]

    assert len(図一覧) == 16
    for fig in 図一覧:
        assert isinstance(fig, go.Figure)
        assert fig.layout.font.family == theme.JP_FONT


def test_画面2から4の図も0件で落ちない():
    空 = pd.DataFrame()

    図一覧 = [
        products_figures.ABC分析(空),
        products_figures.カテゴリ別売上構成(空),
        products_figures.顧客区分とカテゴリ(空),
        products_figures.商品の売上と数量(空),
        products_figures.カテゴリ別の稼働台数(空),
        products_figures.商品と月のヒートマップ(空),
        customers_figures.顧客区分別の3指標(空),
        customers_figures.売上集中度カーブ(空),
        customers_figures.リピート回数別の顧客数(空),
        customers_figures.地域別売上(空),
        customers_figures.顧客セグメント(空),
        utilization_figures.稼働台数の推移(空),
        utilization_figures.契約期間別の延長率(空),
        utilization_figures.ステータス構成(空),
        utilization_figures.契約期間とカテゴリの延長率(空),
        utilization_figures.コホートの継続状況(空),
    ]

    for fig in 図一覧:
        assert isinstance(fig, go.Figure)
        assert len(fig.layout.annotations) == 1
