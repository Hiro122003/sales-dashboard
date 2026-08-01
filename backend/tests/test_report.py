"""PowerPointレポートのテスト。

守りたいのは3つ。
    ・**数字が壊れていたらレポートを作らない** (それらしい資料が出回るのを防ぐ)
    ・画像ではなくネイティブ図表で作られている
    ・日本語ファイル名がブラウザで扱える形で返る
"""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from backend.app import config
from backend.app.db import get_connection
from backend.app.main import app
from backend.app.services import report as report_service

# 設計書1.9節で定めた構成
想定スライド数 = 20
想定図表数 = 16


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


@pytest.fixture(scope="module")
def conn():
    if not config.DB_PATH.exists():
        pytest.skip("DBがありません")

    接続 = get_connection(config.DB_PATH)
    yield 接続
    接続.close()


@pytest.fixture(scope="module")
def レポートの中身(conn):
    """1度だけ生成して使い回す (毎回作ると遅いため)。"""
    return report_service.build_report(conn)


@pytest.fixture(scope="module")
def プレゼン(レポートの中身):
    return Presentation(BytesIO(レポートの中身))


# ---------------------------------------------------------------
# 1. 検算 — 壊れていたら作らない
# ---------------------------------------------------------------


def test_検算が通る(conn):
    総売上 = report_service.検算する(conn)
    assert 総売上 == 2_009_825_000


def test_按分がずれていたらレポートを作らない(conn, monkeypatch):
    """★内部整合が崩れたら止める★ どんなデータでも成り立つべき条件。"""

    def わざとずらす(接続, f):
        return {"総売上": 999, "契約数": 1, "明細数": 1, "顧客数": 1}

    monkeypatch.setattr(report_service.revenue_service, "get_total_revenue", わざとずらす)

    with pytest.raises(report_service.レポート生成中止) as エラー:
        report_service.検算する(conn)

    assert "按分" in str(エラー.value)


def test_付属データで総売上が違ったらレポートを作らない(conn, monkeypatch):
    """★既知の値との照合★

    契約数・明細数が付属データと同じなのに総売上が違う = 壊れている。
    """

    def 総売上だけ壊す(接続, f):
        return {
            "総売上": 1_234_567,
            "契約数": report_service.既知の契約数,
            "明細数": report_service.既知の明細数,
            "顧客数": 325,
        }

    monkeypatch.setattr(report_service.revenue_service, "get_total_revenue", 総売上だけ壊す)
    monkeypatch.setattr(
        report_service, "検算する", report_service.検算する
    )  # 元のまま使う

    # 按分の比較で先に引っかかるので、按分も同じ値にしておく
    class 偽の接続:
        def execute(self, sql):
            class 結果:
                def fetchone(self):
                    return [1_234_567]

            return 結果()

    with pytest.raises(report_service.レポート生成中止) as エラー:
        report_service.検算する(偽の接続())

    assert "総売上" in str(エラー.value)


def test_別のデータなら既知の値と違っても作れる(conn, monkeypatch):
    """★アップロードで別データに入れ替えた場合★

    件数が付属データと違えば、総売上が違っても止めない。
    ここで止めると、正しい別データでレポートが作れなくなる。
    """

    def 別のデータ(接続, f):
        return {"総売上": 5_000_000, "契約数": 100, "明細数": 300, "顧客数": 20}

    monkeypatch.setattr(report_service.revenue_service, "get_total_revenue", 別のデータ)

    class 偽の接続:
        def execute(self, sql):
            class 結果:
                def fetchone(self):
                    return [5_000_000]  # 按分は一致している

            return 結果()

    # 例外が出ないこと
    総売上 = report_service.検算する(偽の接続())
    assert 総売上 == 5_000_000


# ---------------------------------------------------------------
# 2. 構成 — 20スライド / ネイティブ図表16個
# ---------------------------------------------------------------


def test_スライド数(プレゼン):
    assert len(プレゼン.slides) == 想定スライド数


def test_ネイティブ図表の数(プレゼン):
    図表の数 = 0
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            if shape.has_chart:
                図表の数 += 1

    assert 図表の数 == 想定図表数


def test_画像を貼っていない(プレゼン):
    """★画像貼付方式は採らない★

    ネイティブ図表なら受け取った人が編集でき、生成も速くファイルも小さい。
    """
    画像の数 = 0
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            # 13 = PICTURE
            if shape.shape_type == 13:
                画像の数 += 1

    assert 画像の数 == 0


def test_ファイルが小さい(レポートの中身):
    """画像貼付だと1.8MBになる。ネイティブ図表なら200KB以下。"""
    assert len(レポートの中身) < 300 * 1024


def test_図表に日本語フォントが当たっている(プレゼン):
    """フォント指定が無いと日本語が化ける。"""
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            if shape.has_chart:
                assert shape.chart.font.name == "Meiryo"


def test_ワイド画面(プレゼン):
    assert round(プレゼン.slide_width.inches, 2) == 13.33


# ---------------------------------------------------------------
# 3. 中身 — 誤読防止の記述が入っているか
# ---------------------------------------------------------------


def _全部の文字を集める(プレゼン):
    文字 = []
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                文字.append(shape.text_frame.text)
    return "\n".join(文字)


def test_粒度トラップの説明が入っている(プレゼン):
    """★4.20倍に膨らむ話をレポートでも説明する★"""
    文字 = _全部の文字を集める(プレゼン)

    assert "契約金額合計" in 文字
    assert "派生列" in 文字
    assert "4.20倍" in 文字
    assert "明細計 + 配送料" in 文字


def test_打ち切りの説明が入っている(プレゼン):
    """★延長率の誤読防止★"""
    文字 = _全部の文字を集める(プレゼン)

    assert "まだ分からない" in 文字
    assert "返却済+延長" in 文字
    assert "422件すべてが「契約中」" in 文字


def test_配送料の扱いが書いてある(プレゼン):
    文字 = _全部の文字を集める(プレゼン)
    assert "配送料は契約単位の費目" in 文字


def test_ダミーデータであることが書いてある(プレゼン):
    文字 = _全部の文字を集める(プレゼン)
    assert "ダミーデータ" in 文字


def test_延長率の図は確定分が0件なら棒を出さない(プレゼン):
    """★36ヶ月を0%と描かない★

    値を None にすることで棒が描かれない。0 を入れてはいけない。
    """
    延長率の図 = None
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and "打ち切り" in shape.text_frame.text:
                for 他 in slide.shapes:
                    if 他.has_chart:
                        延長率の図 = 他.chart

    assert 延長率の図 is not None

    系列 = list(延長率の図.plots[0].series)
    assert len(系列) == 2  # 全契約 と 返却済+延長 の2系列

    確定分 = list(系列[1].values)
    # 36ヶ月 (最後) が None であること
    assert 確定分[-1] is None
    # 他は 11〜14% に収まる
    for 値 in 確定分[:-1]:
        assert 11.0 <= 値 <= 14.0


def test_粒度トラップの図が正しい2本になっている(プレゼン):
    """誤った値と正しい値を並べた棒グラフ。"""
    対象 = None
    for slide in プレゼン.slides:
        for shape in slide.shapes:
            if shape.has_text_frame and "売上の算出方法" in shape.text_frame.text:
                for 他 in slide.shapes:
                    if 他.has_chart:
                        対象 = 他.chart

    assert 対象 is not None

    値 = list(list(対象.plots[0].series)[0].values)
    assert 値[0] == 8_438_058_800  # 誤り
    assert 値[1] == 2_009_825_000  # 正しい


# ---------------------------------------------------------------
# 4. キャッシュ
# ---------------------------------------------------------------


@pytest.fixture
def 一時キャッシュ(tmp_path, monkeypatch):
    パス = tmp_path / "cache" / "report.pptx"
    monkeypatch.setattr(config, "REPORT_CACHE_PATH", パス)
    return パス


def test_初回は生成してキャッシュに保存する(conn, 一時キャッシュ):
    assert not 一時キャッシュ.exists()

    中身 = report_service.get_report_bytes(conn)

    assert 一時キャッシュ.exists()
    assert 一時キャッシュ.read_bytes() == 中身


def test_2回目はキャッシュを返す(conn, 一時キャッシュ):
    """★待ち時間ゼロにするための仕組み★"""
    report_service.get_report_bytes(conn)

    # キャッシュの中身を目印付きに書き換える。
    # 再生成されていればこの中身は返らない
    一時キャッシュ.write_bytes(b"cached-marker")

    中身 = report_service.get_report_bytes(conn)
    assert 中身 == b"cached-marker"


def test_refreshでキャッシュを無視して作り直す(conn, 一時キャッシュ):
    一時キャッシュ.parent.mkdir(parents=True, exist_ok=True)
    一時キャッシュ.write_bytes(b"cached-marker")

    中身 = report_service.get_report_bytes(conn, use_cache=False)

    assert 中身 != b"cached-marker"
    # 作り直した内容でキャッシュも更新される
    assert 一時キャッシュ.read_bytes() == 中身


def test_キャッシュを捨てられる(一時キャッシュ):
    一時キャッシュ.parent.mkdir(parents=True, exist_ok=True)
    一時キャッシュ.write_bytes(b"x")

    report_service.clear_cache()

    assert not 一時キャッシュ.exists()


# ---------------------------------------------------------------
# 5. ダウンロードのエンドポイント
# ---------------------------------------------------------------


def test_ダウンロードできる(client):
    応答 = client.get("/api/report/pptx")

    assert 応答.status_code == 200
    assert 応答.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )

    # 中身がpptxとして開けること
    prs = Presentation(BytesIO(応答.content))
    assert len(prs.slides) == 想定スライド数


def test_日本語ファイル名がRFC5987で返る(client):
    """★Content-Disposition に日本語をそのまま書くとブラウザが解釈できない★

    filename*=UTF-8''<percent-encoded> の形式で指定する。
    """
    応答 = client.get("/api/report/pptx")
    ヘッダ = 応答.headers["content-disposition"]

    assert "attachment" in ヘッダ
    assert "filename*=UTF-8''" in ヘッダ

    # 日本語が生のまま入っていないこと
    assert "レンタル" not in ヘッダ

    # パーセントエンコードされた名前が復元できること
    from urllib.parse import unquote

    エンコード部分 = ヘッダ.split("filename*=UTF-8''")[1]
    assert unquote(エンコード部分) == report_service.REPORT_FILENAME

    # 古いブラウザ向けのASCII名も併記してあること
    assert 'filename="report.pptx"' in ヘッダ


def test_refreshパラメータが効く(client):
    応答 = client.get("/api/report/pptx?refresh=true")

    assert 応答.status_code == 200
    assert len(応答.content) > 0


def test_レポートのエンドポイントが1つだけ(client):
    パス一覧 = client.get("/openapi.json").json()["paths"]

    レポート関連 = []
    for パス in パス一覧:
        if パス.startswith("/api/report"):
            レポート関連.append(パス)

    assert レポート関連 == ["/api/report/pptx"]
