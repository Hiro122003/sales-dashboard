"""Dash画面のテスト。

ブラウザ操作までは自動化しない (そこは実機で確認する)。
ここで守るのは、**リファクタで壊れやすい配線**の部分。

    ・FastAPIにマウントした状態で画面とコールバックが配信されるか
    ・figures が DataFrame だけで go.Figure を返せるか (DBに触っていないか)
    ・0件のときに落ちないか
    ・色が theme の辞書から引かれているか
"""

import pandas as pd
import plotly.graph_objects as go
import pytest
from fastapi.testclient import TestClient

from backend.app.dashboard import theme
from backend.app.dashboard.components import filter_bar
from backend.app.dashboard.figures import revenue as revenue_figures
from backend.app.filters import Filters
from backend.app.main import app
from backend.app.services import revenue as revenue_service


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# ---------------------------------------------------------------
# マウント — FastAPIとDashが同居できているか
# ---------------------------------------------------------------


def test_ダッシュボードが配信される(client):
    応答 = client.get("/dash/revenue")

    assert 応答.status_code == 200
    assert "レンタル売上ダッシュボード" in 応答.text


def test_コールバックの受け口が生きている(client):
    """ブラウザがPOSTする先。ここが404だと画面は出るのにグラフが更新されない。"""
    応答 = client.get("/dash/_dash-dependencies")

    assert 応答.status_code == 200
    assert isinstance(応答.json(), list)
    assert len(応答.json()) > 0


def test_Dashをマウントしてもapiとdocsは生きている(client):
    """"/dash" は前方一致で広く当たるので、他を飲み込んでいないか確かめる。"""
    assert client.get("/api/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/api/kpi").json()["total_revenue"] == 2_009_825_000


def _部品をたどる(部品, 見つけたID):
    """レイアウトの木をたどって id を集める。"""
    部品のID = getattr(部品, "id", None)
    if 部品のID is not None:
        見つけたID.add(部品のID)

    子 = getattr(部品, "children", None)
    if isinstance(子, (list, tuple)):
        for 孫 in 子:
            _部品をたどる(孫, 見つけたID)
    elif 子 is not None:
        _部品をたどる(子, 見つけたID)


def test_フィルタバーはページの外に置かれている():
    """★全画面でフィルタを共有するための構造★

    フィルタバーやヘッダーをページ側に置くと、画面を移動するたびに
    部品が作り直されて値が初期値に戻り、filter-store を上書きしてしまう。
    その結果「売上サマリーで絞った条件が顧客分析に引き継がれない」になる。

    ページの中身にフィルタ部品が含まれていないことを固定する。
    """
    from backend.app.dashboard.components.filter_bar import FILTER_INPUT_IDS
    from backend.app.dashboard.pages import customers, ml, products, revenue, utilization

    for ページ in [revenue, products, customers, utilization, ml]:
        ページのID = set()
        _部品をたどる(ページ.layout(), ページのID)

        for フィルタID in FILTER_INPUT_IDS:
            assert フィルタID not in ページのID, (
                f"{ページ.NAME} がフィルタ部品 {フィルタID} を持っています。"
                "フィルタバーはアプリ全体で1つだけにしてください"
            )

        assert "filter-summary" not in ページのID
        assert "nav-links" not in ページのID


def test_アプリ全体のレイアウトがフィルタバーを持つ():
    """ページの外に、たしかに1つ置かれていること。"""
    from backend.app.dashboard.components.filter_bar import FILTER_INPUT_IDS
    from backend.app.main import dash_app

    全体のID = set()
    _部品をたどる(dash_app.layout, 全体のID)

    for フィルタID in FILTER_INPUT_IDS:
        assert フィルタID in 全体のID

    assert "filter-store" in 全体のID
    assert "nav-links" in 全体のID
    assert "url" in 全体のID


def test_ページが登録されている():
    import dash

    パス一覧 = []
    for ページ in dash.page_registry.values():
        パス一覧.append(ページ["path"])

    assert "/revenue" in パス一覧


def test_画面のリンクにdashの接頭辞が付く(client):
    """★dcc.Link は requests_pathname_prefix を自動で付けない★

    href="/revenue" のままだとブラウザが http://localhost:8000/revenue へ行き、
    マウント先 (/dash) の外に出てしまう。dash.get_relative_path() を
    通しているかを、部品を直接組み立てて確認する。

    (HTTPで取れる /_dash-layout には page_container の中身が入らない。
     各ページのレイアウトはブラウザ側のルーターが後から差し込むため)
    """
    from backend.app.dashboard.components.header import build_nav

    リンク一覧 = build_nav("/revenue")

    href一覧 = []
    for リンク in リンク一覧:
        href一覧.append(リンク.href)

    assert len(href一覧) == 5
    for href in href一覧:
        assert href.startswith("/dash/"), f"接頭辞が付いていません: {href}"

    assert "/dash/revenue" in href一覧
    assert "/dash/products" in href一覧


# ---------------------------------------------------------------
# figures — DataFrameだけで図が作れるか
# ---------------------------------------------------------------


@pytest.fixture(scope="module")
def 全データの月次():
    from backend.app.config import DB_PATH
    from backend.app.db import get_connection

    conn = get_connection(DB_PATH)
    try:
        条件 = Filters()
        契約 = pd.DataFrame(revenue_service.get_monthly_revenue(conn, 条件, "contract"))
        按分 = pd.DataFrame(revenue_service.get_monthly_revenue(conn, 条件, "accrual"))
        内訳 = pd.DataFrame(revenue_service.get_revenue_breakdown(conn, 条件))
        年度月次 = pd.DataFrame(revenue_service.get_fiscal_monthly(conn, 条件))
        増減 = pd.DataFrame(revenue_service.get_fiscal_waterfall(conn, 条件))
    finally:
        conn.close()

    return {
        "契約": 契約,
        "按分": 按分,
        "内訳": 内訳,
        "年度月次": 年度月次,
        "増減": 増減,
    }


def test_月次売上の図(全データの月次):
    fig = revenue_figures.月次売上(全データの月次["契約"], 全データの月次["按分"], "contract")

    assert isinstance(fig, go.Figure)
    # 棒 (選んだ基準) と 折れ線 (もう一方) の2本
    assert len(fig.data) == 2
    assert fig.data[0].type == "bar"
    assert fig.data[1].type == "scatter"
    # 折れ線は第2軸に置く (桁が違うため)
    assert fig.data[1].yaxis == "y2"


def test_月次売上は基準を入れ替えると名前が入れ替わる(全データの月次):
    契約が主 = revenue_figures.月次売上(全データの月次["契約"], 全データの月次["按分"], "contract")
    按分が主 = revenue_figures.月次売上(全データの月次["按分"], 全データの月次["契約"], "accrual")

    assert 契約が主.data[0].name == "契約ベース"
    assert 按分が主.data[0].name == "按分ベース"


def test_認識売上の内訳は積み上げ(全データの月次):
    fig = revenue_figures.認識売上の内訳(全データの月次["内訳"])

    assert fig.layout.barmode == "stack"
    assert len(fig.data) == 2


def test_年度別の月次推移は年度内の並びになる(全データの月次):
    fig = revenue_figures.年度別の月次推移(全データの月次["年度月次"])

    assert len(fig.data) == 2
    # x軸は4月始まり。暦順にすると年度の途中で切れて比較できない
    assert list(fig.data[0].x)[0] == "4月"
    assert list(fig.data[0].x)[-1] == "3月"


def test_ヒートマップは12ヶ月ぶんの列を持つ(全データの月次):
    fig = revenue_figures.年度と月のヒートマップ(全データの月次["年度月次"])

    assert fig.data[0].type == "heatmap"
    assert len(fig.data[0].x) == 12
    assert len(fig.data[0].z) == 2  # FY2024 と FY2025


def test_増減分解は始点と終点を持つ(全データの月次):
    fig = revenue_figures.年度の増減分解(全データの月次["増減"], 857_996_400, 1_151_828_600)

    assert fig.data[0].type == "waterfall"

    ラベル = list(fig.data[0].x)
    assert ラベル[0] == "FY2024"
    assert ラベル[-1] == "FY2025"
    # カテゴリ3つ + 配送料 が間に入る
    assert "配送料" in ラベル

    測定 = list(fig.data[0].measure)
    assert 測定[0] == "absolute"
    assert 測定[-1] == "total"


def test_図はすべて共通レイアウトを通っている(全データの月次):
    """フォントが揃っていないと日本語が豆腐になる画面が出る。"""
    図一覧 = [
        revenue_figures.月次売上(全データの月次["契約"], 全データの月次["按分"], "contract"),
        revenue_figures.認識売上の内訳(全データの月次["内訳"]),
        revenue_figures.年度別の月次推移(全データの月次["年度月次"]),
        revenue_figures.年度と月のヒートマップ(全データの月次["年度月次"]),
        revenue_figures.年度の増減分解(全データの月次["増減"], 1, 2),
    ]

    for fig in 図一覧:
        assert fig.layout.font.family == theme.JP_FONT
        assert fig.layout.template is not None


# ---------------------------------------------------------------
# 0件のとき
# ---------------------------------------------------------------


def test_空のDataFrameでも落ちない():
    """絞り込みの結果0件になっても、例外ではなく説明付きの図を返すこと。"""
    空 = pd.DataFrame()

    図一覧 = [
        revenue_figures.月次売上(空, 空, "contract"),
        revenue_figures.認識売上の内訳(空),
        revenue_figures.年度別の月次推移(空),
        revenue_figures.年度と月のヒートマップ(空),
        revenue_figures.年度の増減分解(空, 0, 0),
    ]

    for fig in 図一覧:
        assert isinstance(fig, go.Figure)
        assert len(fig.layout.annotations) == 1
        assert "データ" in fig.layout.annotations[0].text


# ---------------------------------------------------------------
# theme — 色が固定されているか
# ---------------------------------------------------------------


def test_意味を持つ色がすべて定義されている():
    """同じカテゴリがグラフによって違う色になってはいけない。"""
    assert set(theme.CATEGORY_COLORS) == {"家具", "家電", "機材"}
    assert set(theme.CUSTOMER_COLORS) == {"個人", "法人"}
    assert set(theme.STATUS_COLORS) == {"返却済", "契約中", "延長"}
    assert set(theme.ABC_COLORS) == {"A", "B", "C"}
    assert set(theme.BASIS_COLORS) == {"契約ベース", "按分ベース"}


def test_DBのカテゴリがすべて色を持っている(client):
    """データにあるのに色が無い、という取りこぼしを防ぐ。"""
    選択肢 = client.get("/api/filters").json()

    for カテゴリ in 選択肢["category"]:
        assert カテゴリ in theme.CATEGORY_COLORS
    for 区分 in 選択肢["customer_type"]:
        assert 区分 in theme.CUSTOMER_COLORS
    for ステータス in 選択肢["status"]:
        assert ステータス in theme.STATUS_COLORS


def test_タイトルと凡例の居場所が分かれている():
    """★タイトルが凡例に隠れないようにする★

    Plotlyはタイトルも横並びの凡例も「上の余白」に置くため、
    余白が狭いと重なってタイトルが読めなくなる。
    凡例を出す図では余白を広く取り、タイトルは図の一番上に固定する。
    """
    import plotly.graph_objects as go

    凡例あり = theme.apply_layout(go.Figure(), title="テスト", height=420, showlegend=True)

    # 凡例 (高さ約30px) とタイトル (約27px) が並んで入る余白があること
    assert 凡例あり.layout.margin.t >= 90

    # タイトルは図全体を基準に上端へ固定する
    assert 凡例あり.layout.title.yref == "container"
    assert 凡例あり.layout.title.yanchor == "top"
    assert 凡例あり.layout.title.y == pytest.approx(1 - 18 / 420)

    # 凡例はグラフ領域のすぐ上 (タイトルより下)
    assert 凡例あり.layout.legend.y == 1.02
    assert 凡例あり.layout.legend.yanchor == "bottom"


def test_凡例が無い図は余白を詰める():
    """凡例を出さない図まで広げると間延びする。"""
    import plotly.graph_objects as go

    凡例なし = theme.apply_layout(go.Figure(), title="テスト", height=420, showlegend=False)

    assert 凡例なし.layout.margin.t < 90


def test_タイトルの位置は高さに追従する():
    """余白はピクセルで効くので、高さが変わればタイトルのyも変わる。"""
    import plotly.graph_objects as go

    低い = theme.apply_layout(go.Figure(), title="テスト", height=420)
    高い = theme.apply_layout(go.Figure(), title="テスト", height=620)

    assert 低い.layout.title.y == pytest.approx(1 - 18 / 420)
    assert 高い.layout.title.y == pytest.approx(1 - 18 / 620)
    # 図が高いほど、上端からの割合としては上に寄る
    assert 高い.layout.title.y > 低い.layout.title.y


def test_金額の表示形式():
    assert theme.format_yen(2_009_825_000) == "20.10億円"
    assert theme.format_yen(31_417_100) == "3,142万円"
    assert theme.format_yen(None) == "-"


# ---------------------------------------------------------------
# フィルタバー
# ---------------------------------------------------------------


def test_期間スライダーの月一覧():
    月一覧 = filter_bar.月の一覧を作る("2024-04", "2026-03")

    assert len(月一覧) == 24
    assert 月一覧[0] == "2024-04"
    assert 月一覧[-1] == "2026-03"
    # 年またぎが正しく進むこと
    assert 月一覧[9] == "2025-01"


def test_フィルタ部品のIDが揃っている():
    """callbacks 側と綴りがずれると、無言で動かなくなる。"""
    assert len(filter_bar.FILTER_INPUT_IDS) == 6
    assert filter_bar.ID_CATEGORY in filter_bar.FILTER_INPUT_IDS
