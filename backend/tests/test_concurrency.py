"""同時アクセスのテスト。

**逐次アクセスでは見つからない不具合を捕まえるのが目的。**

FastAPIは同期の依存関係とエンドポイント本体を、スレッドプールの別スレッドで
実行することがある。SQLite接続は既定で「作成したスレッド以外からの使用」を
拒否するため、同時アクセスが起きると500になる。

この不具合は逐次実行のテスト (TestClientの普通の使い方) では再現しない。
実際、他の233件のテストはすべて通っていたのにブラウザからの同時取得で落ちた。
"""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


# 画面が起動時にまとめて叩くエンドポイント (トップページと同じ組み合わせ)
同時に叩くパス = [
    "/api/kpi?date_from=2024-04&date_to=2026-03",
    "/api/revenue/fiscal",
    "/api/products/category",
    "/api/last-updated",
]


def test_トップページの4本を同時に叩いても全部通る(client):
    """★ブラウザは複数のAPIを同時に投げる★

    1本ずつなら通るのに同時だと500になる、という状態を防ぐ。
    """
    def 叩く(パス):
        応答 = client.get(パス)
        return パス, 応答.status_code

    with ThreadPoolExecutor(max_workers=len(同時に叩くパス)) as 実行者:
        結果一覧 = list(実行者.map(叩く, 同時に叩くパス))

    for パス, ステータス in 結果一覧:
        assert ステータス == 200, f"{パス} が {ステータス} を返しました"


def test_同じエンドポイントを並列に叩いても通る(client):
    """負荷をかけて、スレッドをまたぐ使い方を確実に発生させる。"""
    def 叩く(_番号):
        return client.get("/api/kpi").status_code

    with ThreadPoolExecutor(max_workers=8) as 実行者:
        結果一覧 = list(実行者.map(叩く, range(24)))

    assert all(ステータス == 200 for ステータス in 結果一覧)


def test_重い集計を並列に叩いても通る(client):
    """接続を長く持つエンドポイントほどスレッドをまたぎやすい。"""
    パス一覧 = [
        "/api/utilization/category",
        "/api/utilization/cohort",
        "/api/products/monthly",
        "/api/customers/concentration",
        "/api/status/extension",
        "/api/revenue/monthly?basis=accrual",
    ]

    def 叩く(パス):
        return パス, client.get(パス).status_code

    with ThreadPoolExecutor(max_workers=len(パス一覧)) as 実行者:
        結果一覧 = list(実行者.map(叩く, パス一覧))

    for パス, ステータス in 結果一覧:
        assert ステータス == 200, f"{パス} が {ステータス} を返しました"


def test_接続はスレッドをまたいで使える():
    """★この設定が外れると本番で500になる★

    FastAPIの依存関係とエンドポイントは別スレッドで動きうるため、
    接続をスレッドをまたいで使えるようにしておく必要がある。
    """
    from backend.app.config import DB_PATH
    from backend.app.db import get_connection

    if not DB_PATH.exists():
        pytest.skip("DBがありません")

    conn = get_connection(DB_PATH)
    try:
        # 別スレッドから同じ接続を使う。check_same_thread=True だとここで落ちる
        def 別スレッドで数える():
            return conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]

        with ThreadPoolExecutor(max_workers=1) as 実行者:
            件数 = 実行者.submit(別スレッドで数える).result()

        assert 件数 == 8_182
    finally:
        conn.close()
