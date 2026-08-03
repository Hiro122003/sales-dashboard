"""APIエンドポイントのテスト。

services のテスト (test_services.py) で集計そのものは守っているので、
ここで見るのは「APIの層で数字が変わっていないか」と「入出力の形」。

TestClient はアプリを直接呼ぶのでサーバを起動しなくても動く。
"""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

# services のテストと同じ正解値
総売上 = 2_009_825_000
明細計合計 = 1_978_407_900
配送料合計 = 31_417_100
契約数 = 8_182
顧客数 = 325
明細数 = 26_531


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# ---------------------------------------------------------------
# 稼働確認・メタ
# ---------------------------------------------------------------


def test_health(client):
    応答 = client.get("/api/health")

    assert 応答.status_code == 200
    データ = 応答.json()
    assert データ["status"] == "ok"
    assert データ["contract_count"] == 契約数


def test_ルートの扱いはフロントエンドの有無で決まる(client):
    """★本番は "/" でNext.jsの静的書き出しを配信する★

    frontend/out がある   → そこを配信する (単一コンテナ構成)
    frontend/out が無い   → 開発中とみなして /docs へ送る

    どちらの場合も、"/" が /api や /dash を飲み込んでいないことが重要。
    """
    from backend.app import config

    応答 = client.get("/", follow_redirects=False)

    if config.FRONTEND_DIR.is_dir():
        # 静的書き出しを配信している
        assert 応答.status_code == 200
        assert "レンタル売上ダッシュボード" in 応答.text
    else:
        # まだビルドしていない状態
        assert 応答.status_code == 307
        assert 応答.headers["location"] == "/docs"


def test_フロントエンドをマウントしてもAPIとDashが生きている(client):
    """★"/" は何にでも当たるので、マウント順を間違えると全部飲み込む★"""
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/kpi").json()["total_revenue"] == 総売上
    assert client.get("/docs").status_code == 200
    assert client.get("/dash/revenue").status_code == 200


def test_OpenAPIが生成できる(client):
    """全エンドポイントのスキーマが壊れていないことの確認。"""
    応答 = client.get("/openapi.json")

    assert 応答.status_code == 200
    パス一覧 = 応答.json()["paths"]

    # 設計書 2.3節で定めたエンドポイントが揃っているか
    必要なパス = [
        "/api/health",
        "/api/filters",
        "/api/last-updated",
        "/api/kpi",
        "/api/revenue/monthly",
        "/api/revenue/breakdown",
        "/api/revenue/fiscal",
        "/api/products/abc",
        "/api/products/category",
        "/api/customers/top",
        "/api/customers/concentration",
        "/api/customers/repeat",
        "/api/utilization/monthly",
        "/api/status/extension",
    ]
    for パス in 必要なパス:
        assert パス in パス一覧, f"{パス} が OpenAPI にありません"


def test_フィルタの選択肢(client):
    データ = client.get("/api/filters").json()

    assert データ["customer_type"] == ["個人", "法人"]
    assert データ["category"] == ["家具", "家電", "機材"]
    assert データ["rental_months"] == [1, 3, 6, 12, 24, 36]
    assert データ["date_max"] == "2026-03"
    assert データ["accrual_month_max"] == "2029-02"


def test_データ最終更新(client):
    データ = client.get("/api/last-updated").json()

    assert データ["total_revenue"] == 総売上
    assert データ["item_count"] == 明細数


# ---------------------------------------------------------------
# KPI
# ---------------------------------------------------------------


def test_KPIが総売上を返す(client):
    データ = client.get("/api/kpi").json()

    assert データ["total_revenue"] == 総売上
    assert データ["contract_count"] == 契約数
    assert データ["customer_count"] == 顧客数
    assert データ["item_count"] == 明細数
    assert データ["shipping_included"] is True


def test_KPIのキーが英語になっている(client):
    """services は日本語キーで返すが、JSONは英語キーで出すこと。"""
    データ = client.get("/api/kpi").json()

    assert "総売上" not in データ
    assert "total_revenue" in データ


def test_KPIの継続収益比率は期間指定で変わる(client):
    """★同じ指標でも期間の指定で数字が変わる★"""
    期間なし = client.get("/api/kpi").json()
    データ期間 = client.get("/api/kpi?date_from=2024-04&date_to=2026-03").json()

    assert 期間なし["recurring_ratio"] == pytest.approx(94.0, abs=0.1)
    assert データ期間["recurring_ratio"] == pytest.approx(89.5, abs=0.1)

    # 初期費用の実額は同じ。変わるのは分母だけ
    assert 期間なし["initial_revenue"] == データ期間["initial_revenue"] == 120_914_700

    # どの期間で割ったかがレスポンスに入っていること
    assert 期間なし["ratio_period"]["start"] is None
    assert データ期間["ratio_period"]["start"] == "2024-04"


# ---------------------------------------------------------------
# 売上
# ---------------------------------------------------------------


def test_月次売上は基準を切り替えられる(client):
    契約ベース = client.get("/api/revenue/monthly?basis=contract").json()
    按分ベース = client.get("/api/revenue/monthly?basis=accrual").json()

    契約ベースの合計 = 0
    for 行 in 契約ベース:
        契約ベースの合計 += 行["revenue"]

    按分ベースの合計 = 0
    for 行 in 按分ベース:
        按分ベースの合計 += 行["revenue"]

    assert 契約ベースの合計 == 按分ベースの合計 == 総売上

    # 契約ベースは2026-03で終わり、按分は2029-02まで続く
    assert 契約ベース[-1]["month"] == "2026-03"
    assert 按分ベース[-1]["month"] == "2029-02"


def test_基準を省略すると契約ベースになる(client):
    既定 = client.get("/api/revenue/monthly").json()
    契約ベース = client.get("/api/revenue/monthly?basis=contract").json()

    assert 既定 == 契約ベース


def test_不正な基準は422になる(client):
    応答 = client.get("/api/revenue/monthly?basis=unknown")

    assert 応答.status_code == 422


def test_内訳の合計が総売上と一致する(client):
    行一覧 = client.get("/api/revenue/breakdown").json()

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["recurring"] + 行["initial"]

    assert 合計 == 総売上


def test_年度別(client):
    行一覧 = client.get("/api/revenue/fiscal").json()

    assert len(行一覧) == 2
    assert 行一覧[0]["fiscal_year"] == 2024
    assert 行一覧[0]["revenue"] == 857_996_400
    assert 行一覧[1]["revenue"] == 1_151_828_600


def test_年度かける月(client):
    行一覧 = client.get("/api/revenue/fiscal-monthly").json()

    assert len(行一覧) == 24
    # 4月が年度の先頭になっていること
    assert 行一覧[0]["month"] == "2024-04"
    assert 行一覧[0]["fiscal_month"] == 1
    # 3月は年度の最後
    最後 = 行一覧[-1]
    assert 最後["month"] == "2026-03"
    assert 最後["fiscal_month"] == 12


def test_ウォーターフォール(client):
    行一覧 = client.get("/api/revenue/waterfall").json()

    項目名 = []
    for 行 in 行一覧:
        項目名.append(行["item"])

    # カテゴリ3つ + 配送料 (配送料は按分せず単独項目)
    assert sorted(項目名) == ["家具", "家電", "機材", "配送料"]

    合計の増減 = 0
    for 行 in 行一覧:
        合計の増減 += 行["change"]

    assert 合計の増減 == 1_151_828_600 - 857_996_400


# ---------------------------------------------------------------
# 商品 — 配送料が入らないこと
# ---------------------------------------------------------------


def test_カテゴリ別の合計は明細計であり総売上ではない(client):
    """★配送料の混入を検出する★"""
    行一覧 = client.get("/api/products/category").json()

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]

    assert 合計 == 明細計合計
    assert 総売上 - 合計 == 配送料合計


def test_ABC分析(client):
    行一覧 = client.get("/api/products/abc").json()

    assert len(行一覧) == 22
    assert 行一覧[0]["rank"] == 1
    assert 行一覧[0]["abc"] == "A"
    assert 行一覧[-1]["cumulative_share"] == pytest.approx(100.0, abs=0.001)


def test_機材は法人にしか出てこない(client):
    行一覧 = client.get("/api/products/category-by-customer-type").json()

    個人のカテゴリ = []
    for 行 in 行一覧:
        if 行["customer_type"] == "個人":
            個人のカテゴリ.append(行["category"])

    assert sorted(個人のカテゴリ) == ["家具", "家電"]


def test_商品マスタ(client):
    行一覧 = client.get("/api/products/master").json()
    assert len(行一覧) == 22


# ---------------------------------------------------------------
# 顧客
# ---------------------------------------------------------------


def test_顧客区分別(client):
    行一覧 = client.get("/api/customers/summary").json()

    区分ごと = {}
    for 行 in 行一覧:
        区分ごと[行["customer_type"]] = 行

    assert 区分ごと["法人"]["customer_count"] == 18
    assert 区分ごと["法人"]["revenue"] == 1_588_549_900
    assert 区分ごと["個人"]["customer_count"] == 307


def test_上位顧客の件数指定(client):
    行一覧 = client.get("/api/customers/top?n=5").json()

    assert len(行一覧) == 5
    assert 行一覧[0]["rank"] == 1


def test_上位顧客の件数指定が範囲外なら422(client):
    assert client.get("/api/customers/top?n=0").status_code == 422


def test_集中度カーブ(client):
    カーブ = client.get("/api/customers/concentration").json()

    assert len(カーブ) == 顧客数
    assert カーブ[9]["revenue_share"] == pytest.approx(69.9, abs=0.1)


def test_地域別(client):
    行一覧 = client.get("/api/customers/region").json()

    assert len(行一覧) == 10
    合計 = 0
    for 行 in 行一覧:
        合計 += 行["revenue"]
    assert 合計 == 総売上


# ---------------------------------------------------------------
# 稼働・延長率
# ---------------------------------------------------------------


def test_稼働台数(client):
    行一覧 = client.get("/api/utilization/monthly").json()

    assert 行一覧[0]["month"] == "2024-04"
    assert 行一覧[-1]["month"] == "2029-02"


def test_ステータス構成(client):
    行一覧 = client.get("/api/status/summary").json()

    合計 = 0
    for 行 in 行一覧:
        合計 += 行["contract_count"]

    assert len(行一覧) == 3
    assert 合計 == 契約数


def test_延長率は36ヶ月でnullを返す(client):
    """★JSONに 0 ではなく null が入ること★

    「延長しなかった」ではなく「まだ分からない」を表すため。
    """
    行一覧 = client.get("/api/status/extension").json()

    三十六ヶ月 = None
    for 行 in 行一覧:
        if 行["rental_months"] == 36:
            三十六ヶ月 = 行

    assert 三十六ヶ月["active_count"] == 422
    assert 三十六ヶ月["settled_count"] == 0
    assert 三十六ヶ月["rate_settled"] is None
    assert 三十六ヶ月["rate_all"] == 0.0


def test_延長率の全体値は2つ返る(client):
    データ = client.get("/api/status/extension/summary").json()

    assert データ["rate_all"] == pytest.approx(8.25, abs=0.01)
    assert データ["rate_settled"] == pytest.approx(12.05, abs=0.01)


# ---------------------------------------------------------------
# フィルタの受け取り方
# ---------------------------------------------------------------


def test_カンマ区切りで指定できる(client):
    データ = client.get("/api/kpi?customer_type=個人,法人").json()
    assert データ["total_revenue"] == 総売上


def test_繰り返し指定でも同じ結果になる(client):
    カンマ = client.get("/api/kpi?customer_type=個人,法人").json()
    繰り返し = client.get("/api/kpi?customer_type=個人&customer_type=法人").json()

    assert カンマ["total_revenue"] == 繰り返し["total_revenue"] == 総売上


def test_未指定と全選択が同じ結果になる(client):
    未指定 = client.get("/api/kpi").json()
    全選択 = client.get("/api/kpi?customer_type=個人,法人").json()

    assert 未指定["total_revenue"] == 全選択["total_revenue"]


def test_カテゴリ指定で配送料が外れることがレスポンスに出る(client):
    """★画面が注記を出せるように shipping_included を返す★"""
    データ = client.get("/api/kpi?category=機材").json()

    assert データ["shipping_included"] is False
    assert データ["shipping_fee"] == 0
    assert データ["total_revenue"] == 914_019_700


def test_カテゴリを全部選んでも配送料は入らない(client):
    データ = client.get("/api/kpi?category=家具,家電,機材").json()

    assert データ["shipping_included"] is False
    assert データ["total_revenue"] == 明細計合計


def test_複合フィルタが効く(client):
    問い合わせ = (
        "/api/kpi?date_from=2025-04&date_to=2025-09"
        "&customer_type=法人&category=機材&region=東京都,大阪府&rental_months=12,24"
    )
    データ = client.get(問い合わせ).json()

    assert データ["contract_count"] > 0
    assert データ["shipping_included"] is False
    assert データ["total_revenue"] > 0


def test_契約期間に数値以外を渡すと422(client):
    応答 = client.get("/api/kpi?rental_months=abc")

    assert 応答.status_code == 422
    assert "rental_months" in 応答.json()["detail"]


def test_該当0件でもエラーにならない(client):
    """個人 × 機材 は構造上存在しない組み合わせ。"""
    応答 = client.get("/api/kpi?customer_type=個人&category=機材")

    assert 応答.status_code == 200
    assert 応答.json()["total_revenue"] == 0
    assert 応答.json()["contract_count"] == 0


def test_一覧系は0件でも空配列を返す(client):
    応答 = client.get("/api/products/abc?customer_type=個人&category=機材")

    assert 応答.status_code == 200
    assert 応答.json() == []


# ---------------------------------------------------------------
# CORS — Next.js から呼べること
# ---------------------------------------------------------------


def test_CORSが許可されている(client):
    応答 = client.get("/api/health", headers={"Origin": "http://localhost:3000"})

    assert 応答.status_code == 200
    assert 応答.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_プリフライトが通る(client):
    応答 = client.options(
        "/api/kpi",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert 応答.status_code == 200
    assert 応答.headers["access-control-allow-origin"] == "http://localhost:3000"
