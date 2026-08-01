"""併売分析のテスト。notebooks/03_ml.ipynb の結果と突き合わせる。

**延長予測を実装していないこと**もテストで固定する。
「効かないモデルを画面に出さない」という判断を、あとから崩さないため。
"""

import plotly.graph_objects as go
import pytest
from fastapi.testclient import TestClient

from backend.app.config import DB_PATH
from backend.app.dashboard.figures import ml as ml_figures
from backend.app.db import get_connection
from backend.app.main import app
from backend.app.services import ml as ml_service

# notebook 03 で確認した値
期待 = {
    None: {"契約": 8_182, "商品": 22, "平均商品数": 3.24},
    "個人": {"契約": 5_308, "商品": 12, "ルール": 1_374},
    "法人": {"契約": 2_874, "商品": 17, "ルール": 4_914},
}


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def conn():
    if not DB_PATH.exists():
        pytest.skip("DBがありません")

    接続 = get_connection(DB_PATH)
    yield 接続
    接続.close()


@pytest.fixture(scope="module")
def 法人のルール(conn):
    return ml_service.get_rules(conn, "法人")


@pytest.fixture(scope="module")
def 法人の共起(conn):
    return ml_service.get_cooccurrence(conn, "法人")


# ---------------------------------------------------------------
# 1. バスケット
# ---------------------------------------------------------------


def test_バスケットは契約単位(conn):
    """1契約 = 1バスケット。契約数と一致すること。"""
    概要 = ml_service.get_basket_summary(conn, None)

    assert 概要["contract_count"] == 期待[None]["契約"]
    assert 概要["product_count"] == 期待[None]["商品"]
    assert 概要["avg_products"] == pytest.approx(期待[None]["平均商品数"], abs=0.01)


def test_顧客区分でバスケットが分かれる(conn):
    for 区分 in ["個人", "法人"]:
        概要 = ml_service.get_basket_summary(conn, 区分)
        assert 概要["contract_count"] == 期待[区分]["契約"]
        assert 概要["product_count"] == 期待[区分]["商品"]

    # 個人 + 法人 = 全体
    個人 = ml_service.get_basket_summary(conn, "個人")
    法人 = ml_service.get_basket_summary(conn, "法人")
    assert 個人["contract_count"] + 法人["contract_count"] == 期待[None]["契約"]


def test_同じ商品を複数借りても1回として数える(conn):
    """★バスケットは含む/含まないだけ★

    表の中身が True/False になっていること。数量は考慮しない。
    """
    表 = ml_service.build_basket_table(conn, "法人")

    assert 表.dtypes.unique().tolist() == [bool] or all(表.dtypes == bool)
    # 1契約に同じ商品が2明細あっても列は1つ
    assert len(表.columns) == 期待["法人"]["商品"]


# ---------------------------------------------------------------
# 2. 共起行列
# ---------------------------------------------------------------


def test_共起行列は正方で対称(法人の共起):
    商品数 = len(法人の共起["products"])
    行列 = 法人の共起["matrix"]

    assert 商品数 == 期待["法人"]["商品"]
    assert len(行列) == 商品数

    for 行 in 行列:
        assert len(行) == 商品数

    # 「AとBが一緒に出た回数」は向きによらない
    for i in range(商品数):
        for j in range(商品数):
            assert 行列[i][j] == 行列[j][i]


def test_共起行列の対角は0(法人の共起):
    """★単体の出現回数は0にする★

    値が大きすぎて他のマスが見えなくなるため。
    元の値は single_counts に分けて返す。
    """
    行列 = 法人の共起["matrix"]

    for i in range(len(行列)):
        assert 行列[i][i] == 0

    # 単体の出現回数は別に持っている
    assert len(法人の共起["single_counts"]) == len(法人の共起["products"])
    for 件数 in 法人の共起["single_counts"]:
        assert 件数 > 0


def test_共起行列は出現の多い順に並ぶ(法人の共起):
    件数一覧 = 法人の共起["single_counts"]

    前の値 = None
    for 件数 in 件数一覧:
        if 前の値 is not None:
            assert 件数 <= 前の値
        前の値 = 件数


def test_個人には機材が出てこない(conn):
    """★これが顧客区分を分ける理由★

    全体で分析すると法人だけの現象が埋もれる。
    """
    個人の商品 = set(ml_service.get_cooccurrence(conn, "個人")["products"])

    機材の商品 = {"プロジェクター", "測量機", "監視カメラ", "ネットワーク機器", "WiFiルーター"}
    assert 個人の商品 & 機材の商品 == set()


# ---------------------------------------------------------------
# 3. ルール — notebook 03 と一致すること
# ---------------------------------------------------------------


def test_ルール数が03と一致する(conn, 法人のルール):
    """★既定値 (min_support=0.02 / min_lift=1.0) での件数★"""
    個人のルール = ml_service.get_rules(conn, "個人")

    assert len(個人のルール) == 期待["個人"]["ルール"]
    assert len(法人のルール) == 期待["法人"]["ルール"]


def test_ルールはリフトの高い順(法人のルール):
    前の値 = None
    for ルール in 法人のルール:
        if 前の値 is not None:
            assert ルール["lift"] <= 前の値
        前の値 = ルール["lift"]


def test_ルールの指標が妥当な範囲(法人のルール):
    for ルール in 法人のルール:
        assert 0 < ルール["support"] <= 1
        assert 0 < ルール["confidence"] <= 1
        # min_lift=1.0 で絞っているので必ず1以上
        assert ルール["lift"] >= 1.0


def test_商品名が読める形になっている(法人のルール):
    """frozenset のままだと画面に出せない。"""
    先頭 = 法人のルール[0]

    assert isinstance(先頭["antecedents"], str)
    assert isinstance(先頭["antecedent_items"], list)
    assert 先頭["antecedents"] != ""
    # 表示用の文字列と、図で使うリストの中身が対応していること
    assert 先頭["antecedents"] == ", ".join(先頭["antecedent_items"])


def test_min_supportを上げるとルールが減る(conn):
    """スライダーを動かしたときの挙動。"""
    件数一覧 = []
    for 支持度 in [0.01, 0.02, 0.05, 0.10]:
        ルール = ml_service.get_rules(conn, "法人", min_support=支持度)
        件数一覧.append(len(ルール))

    for 番号 in range(len(件数一覧) - 1):
        assert 件数一覧[番号] >= 件数一覧[番号 + 1]

    assert 件数一覧[0] > 件数一覧[-1]


def test_min_liftを上げるとルールが減る(conn):
    多い = ml_service.get_rules(conn, "法人", min_lift=1.0)
    少ない = ml_service.get_rules(conn, "法人", min_lift=2.0)

    assert len(多い) > len(少ない)
    for ルール in 少ない:
        assert ルール["lift"] >= 2.0


def test_厳しすぎる条件でも落ちない(conn):
    ルール = ml_service.get_rules(conn, "法人", min_support=0.9, min_lift=50.0)
    assert ルール == []


def test_該当0件の顧客区分でも落ちない(conn):
    表 = ml_service.build_basket_table(conn, "存在しない区分")
    assert 表.empty

    assert ml_service.get_rules(conn, "存在しない区分") == []
    assert ml_service.get_cooccurrence(conn, "存在しない区分")["products"] == []


# ---------------------------------------------------------------
# 4. グラフ
# ---------------------------------------------------------------


def test_共起ヒートマップ(法人の共起):
    fig = ml_figures.共起行列(法人の共起)

    assert fig.data[0].type == "heatmap"
    assert len(fig.data[0].x) == 期待["法人"]["商品"]


def test_ルールの分布は散布図(conn):
    散布図用 = ml_service.get_rule_scatter(conn, None, min_support=0.05)
    fig = ml_figures.ルールの分布(散布図用)

    # 個人と法人で系列が分かれる
    名前一覧 = []
    for 系列 in fig.data:
        名前一覧.append(系列.name)

    assert sorted(名前一覧) == ["個人", "法人"]


def test_ネットワーク図は1対1のルールだけ使う(法人のルール, 法人の共起):
    単体の出現回数 = {}
    for 番号, 商品 in enumerate(法人の共起["products"]):
        単体の出現回数[商品] = 法人の共起["single_counts"][番号]

    fig = ml_figures.併売ネットワーク(法人のルール, 単体の出現回数, 上位=10)

    # 線10本 + 節点1系列
    assert len(fig.data) == 11
    assert fig.data[-1].mode == "markers+text"

    # 軸は意味を持たないので消してある
    assert fig.layout.xaxis.visible is False
    assert fig.layout.yaxis.visible is False


def test_MLのグラフも0件で落ちない():
    空の共起 = {"products": [], "matrix": [], "single_counts": []}

    図一覧 = [
        ml_figures.共起行列(空の共起),
        ml_figures.ルールの分布([]),
        ml_figures.併売ネットワーク([], {}),
    ]

    for fig in 図一覧:
        assert isinstance(fig, go.Figure)
        assert len(fig.layout.annotations) == 1


# ---------------------------------------------------------------
# 5. API
# ---------------------------------------------------------------


def test_バスケット概要のAPI(client):
    データ = client.get("/api/ml/basket/summary?customer_type=法人").json()

    assert データ["contract_count"] == 期待["法人"]["契約"]
    assert データ["product_count"] == 期待["法人"]["商品"]


def test_共起行列のAPI(client):
    データ = client.get("/api/ml/basket/matrix?customer_type=個人").json()

    assert len(データ["products"]) == 期待["個人"]["商品"]
    assert len(データ["matrix"]) == 期待["個人"]["商品"]


def test_ルールのAPI(client):
    データ = client.get("/api/ml/basket/rules?customer_type=個人").json()

    assert len(データ) == 期待["個人"]["ルール"]
    assert データ[0]["lift"] >= データ[-1]["lift"]


def test_ルールAPIのパラメータが効く(client):
    緩い = client.get("/api/ml/basket/rules?customer_type=法人&min_support=0.02").json()
    厳しい = client.get("/api/ml/basket/rules?customer_type=法人&min_support=0.10").json()

    assert len(緩い) > len(厳しい)


def test_ルールAPIの範囲外は422(client):
    assert client.get("/api/ml/basket/rules?min_support=0").status_code == 422
    assert client.get("/api/ml/basket/rules?min_support=2").status_code == 422


def test_顧客区分を省略すると全体(client):
    全体 = client.get("/api/ml/basket/summary").json()
    assert 全体["contract_count"] == 期待[None]["契約"]


# ---------------------------------------------------------------
# 6. 実装しないと決めたもの
# ---------------------------------------------------------------


def test_延長予測のエンドポイントが無い(client):
    """★03で予測不能と判明したので実装しない★

    ROC-AUC 約0.5 (コイン投げと同じ)。
    効かないモデルを画面に出すと「それらしい数字が出ているだけ」の誤解を生む。
    あとから足してしまわないよう、無いことをテストで固定する。
    """
    パス一覧 = client.get("/openapi.json").json()["paths"]

    禁止する語 = ["predict", "prediction", "extension-model", "roc", "model"]
    for パス in パス一覧:
        小文字 = パス.lower()
        for 語 in 禁止する語:
            assert 語 not in 小文字, f"予測系のエンドポイントが増えています: {パス}"


def test_MLのエンドポイントは併売分析だけ(client):
    パス一覧 = client.get("/openapi.json").json()["paths"]

    ML関連 = []
    for パス in パス一覧:
        if パス.startswith("/api/ml"):
            ML関連.append(パス)

    assert sorted(ML関連) == [
        "/api/ml/basket/matrix",
        "/api/ml/basket/rules",
        "/api/ml/basket/summary",
    ]


def test_画面5が配信される(client):
    応答 = client.get("/dash/ml")
    assert 応答.status_code == 200
