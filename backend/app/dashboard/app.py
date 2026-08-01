"""Dashインスタンスの生成。

FastAPIの `/dash` にマウントして動かす。そのためパスの前置きが2種類必要になる。

    routes_pathname_prefix   = "/"       Dash自身が認識するパス
    requests_pathname_prefix = "/dash/"  ブラウザがリクエストを投げるパス

FastAPI (Starlette) が `/dash` でマウントすると、WSGIアプリに渡す時点で
プレフィックスを取り除く。つまりDashから見ると自分は "/" で動いている。
一方ブラウザから見ると "/dash/..." にあるので、JSやコールバックの
POST先は "/dash/_dash-update-component" でなければならない。

**この2つがずれるとコールバックだけが404になる** (画面は出るのにグラフが更新されない)。
"""

import dash
from dash import Dash, dcc, html

from . import theme
from .components.filter_bar import render_filter_bar
from .components.header import render_header
from .pages import customers as customers_page
from .pages import ml as ml_page
from .pages import products as products_page
from .pages import revenue as revenue_page
from .pages import utilization as utilization_page

# 登録するページ。ヘッダーのナビゲーションと並び順を合わせること
PAGE_MODULES = [
    revenue_page,
    products_page,
    customers_page,
    utilization_page,
    ml_page,
]

# フィルタの初期値。
# 空リストは「絞り込みなし」を意味する。None と混在させないこと。
DEFAULT_FILTERS = {
    "date_from": None,
    "date_to": None,
    "basis": "contract",
    "customer_type": [],
    "category": [],
    "region": [],
    "rental_months": [],
}


def _フィルタの選択肢を読む():
    """フィルタの選択肢をDBから取る。

    アプリの起動時に1度だけ読む。データを差し替えたときは再起動で反映される。
    """
    from ..db import get_connection
    from ..services import meta

    conn = get_connection()
    try:
        return meta.get_filter_options(conn)
    finally:
        conn.close()


def _ページを登録する():
    """各ページを page_registry に登録する。

    Dash が起動時に1度だけ呼ぶ想定。ページを増やすときはここに追加する。
    """
    # 同じプロセスで2回呼ばれると重複登録になるので、登録済みなら何もしない
    if dash.page_registry:
        return

    for ページ in PAGE_MODULES:
        dash.register_page(
            ページ.__name__,
            path=ページ.PATH,
            name=ページ.NAME,
            title=ページ.NAME,
            layout=ページ.layout,
        )

    # 最初に開いたときは売上サマリーを出す
    dash.register_page(
        "home",
        path="/",
        name=revenue_page.NAME,
        title=revenue_page.NAME,
        layout=revenue_page.layout,
    )


def create_dash_app():
    """Dashアプリを作って返す。FastAPI側からマウントして使う。"""
    app = Dash(
        __name__,
        # ↓ FastAPIにマウントするための前置き。上のdocstringを参照
        requests_pathname_prefix="/dash/",
        routes_pathname_prefix="/",
        use_pages=True,
        # ★ pages_folder を空にして自動探索を切っている ★
        # Dashの自動探索はページのファイルをパスから直接読み込むため、
        # モジュールがパッケージの一部として扱われず
        # `from ...db import get_connection` のような相対importが失敗する。
        # 自分で import して register_page すれば、普通のパッケージとして読める。
        pages_folder="",
        # ページごとにコールバックの対象が変わるので、
        # 起動時のレイアウトに無いIDを許容する
        suppress_callback_exceptions=True,
        title="レンタル売上ダッシュボード",
        update_title="更新中...",
    )

    _ページを登録する()

    # ★ヘッダーとフィルタバーはここで1度だけ作る★
    #
    # ページ側で作ると、画面を移動するたびに部品が作り直され、
    # 値が初期値に戻って filter-store を上書きしてしまう
    # (= 売上サマリーで絞った条件が顧客分析に引き継がれない)。
    # page_container の外に置けば作り直されないので、条件がそのまま残る。
    フィルタバー = render_filter_bar(_フィルタの選択肢を読む())

    app.layout = html.Div(
        style=theme.PAGE_STYLE,
        children=[
            # 絞り込み条件は全画面で共有する。
            # session なのでタブを閉じるまで保持され、リロードしても消えない
            dcc.Store(id="filter-store", storage_type="session", data=DEFAULT_FILTERS),
            # 現在のパスを知るために置く。ナビの選択状態に使う
            dcc.Location(id="url"),
            render_header(),
            html.Div(
                style=theme.CONTENT_STYLE,
                children=[フィルタバー],
            ),
            # 各ページの中身がここに入る
            dash.page_container,
        ],
    )

    return app
