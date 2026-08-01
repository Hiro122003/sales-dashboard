"""全画面共通のヘッダー。

フィルタを全画面で共有する設計の副作用として、
**「今どの条件で見ているか」を見失う事故**が起きやすい。これを防ぐために置く。

ヘッダーに必ず置くもの (設計書 2.5.5):
    ・現在の絞り込み条件のサマリー
    ・フィルタをクリアするボタン
    ・データ最終更新日時
    ・レポート出力ボタン
"""

import dash
from dash import dcc, html

from .. import theme

# 画面の一覧。ナビゲーションに使う。
# パスはDash内部のもの。ブラウザ上では先頭に /dash が付く
PAGES = [
    ("/revenue", "売上サマリー"),
    ("/products", "商品分析"),
    ("/customers", "顧客分析"),
    ("/utilization", "稼働・継続"),
    ("/ml", "併売分析"),
]


def build_nav(現在のパス):
    """画面切り替えのリンク。現在の画面は色を変える。

    ヘッダーはアプリ全体で1つしか作らないため、
    どこを選択中にするかはコールバックでこの関数を呼び直して差し替える。
    """
    リンク一覧 = []

    for パス, 表示名 in PAGES:
        選択中 = パス == 現在のパス

        スタイル = {
            "padding": "8px 14px",
            "borderRadius": "6px",
            "textDecoration": "none",
            "fontSize": "14px",
            "fontWeight": "600" if 選択中 else "400",
            "color": "white" if 選択中 else theme.DARK,
            "backgroundColor": theme.PRIMARY if 選択中 else "transparent",
        }

        # ★ href には必ず dash.get_relative_path() を通す ★
        # dcc.Link は requests_pathname_prefix を自動で付けてくれない。
        # そのまま "/revenue" と書くとブラウザは http://localhost:8000/revenue へ行き、
        # マウント先 (/dash) の外に出てしまう。
        # get_relative_path() が "/dash/revenue" に直してくれる。
        リンク一覧.append(dcc.Link(表示名, href=dash.get_relative_path(パス), style=スタイル))

    return リンク一覧


def render_header():
    """ヘッダー全体を返す。

    ★このヘッダーはアプリ全体で1つだけ作る。★
    ページごとに作り直すと、画面を移動するたびに部品が作り直されて
    絞り込み条件が初期値に戻ってしまうため。

    絞り込みサマリー・最終更新日時・ナビの選択状態は
    中身をコールバックで埋めるので、ここでは入れ物だけ置く。
    """
    return html.Header(
        style={
            "backgroundColor": "white",
            "borderBottom": f"1px solid #E5E7EB",
            "padding": "14px 0",
            "marginBottom": "20px",
        },
        children=[
            html.Div(
                style=theme.CONTENT_STYLE,
                children=[
                    # --- 1段目: タイトルとナビゲーション ---
                    html.Div(
                        style={
                            "display": "flex",
                            "alignItems": "center",
                            "justifyContent": "space-between",
                            "flexWrap": "wrap",
                            "gap": "12px",
                        },
                        children=[
                            html.H1(
                                "レンタル売上ダッシュボード",
                                style={"fontSize": "20px", "margin": 0, "color": theme.DARK},
                            ),
                            html.Nav(
                                id="nav-links",
                                style={"display": "flex", "gap": "4px", "alignItems": "center"},
                            ),
                        ],
                    ),
                    # --- 2段目: 絞り込み条件・更新日時・操作 ---
                    html.Div(
                        style={
                            "display": "flex",
                            "alignItems": "center",
                            "justifyContent": "space-between",
                            "flexWrap": "wrap",
                            "gap": "12px",
                            "marginTop": "12px",
                            "paddingTop": "12px",
                            "borderTop": "1px solid #F0F1F3",
                        },
                        children=[
                            html.Div(
                                style={
                                    "display": "flex",
                                    "alignItems": "center",
                                    "gap": "10px",
                                    "flexWrap": "wrap",
                                },
                                children=[
                                    html.Span(
                                        "表示中:",
                                        style={"fontSize": "12px", "color": theme.GRAY},
                                    ),
                                    # 中身はコールバックで埋める
                                    html.Div(
                                        id="filter-summary",
                                        style={
                                            "display": "flex",
                                            "gap": "6px",
                                            "flexWrap": "wrap",
                                        },
                                    ),
                                    html.Button(
                                        "フィルタをクリア",
                                        id="clear-filters",
                                        n_clicks=0,
                                        style={
                                            "fontSize": "12px",
                                            "padding": "5px 12px",
                                            "borderRadius": "6px",
                                            "border": f"1px solid {theme.GRAY}",
                                            "backgroundColor": "white",
                                            "color": theme.GRAY,
                                            "cursor": "pointer",
                                            "fontFamily": theme.JP_FONT,
                                        },
                                    ),
                                ],
                            ),
                            html.Div(
                                style={
                                    "display": "flex",
                                    "alignItems": "center",
                                    "gap": "14px",
                                },
                                children=[
                                    html.Span(
                                        id="last-updated",
                                        style={"fontSize": "12px", "color": theme.GRAY},
                                    ),
                                    # レポート出力。
                                    #
                                    # コールバックではなく素のリンクにしている。
                                    # ダウンロードはブラウザに任せた方が単純で、
                                    # キャッシュが効いていれば押した瞬間に始まる。
                                    #
                                    # href が "/api/..." なのは、APIがFastAPIの
                                    # ルート直下にあるため (Dashの /dash 配下ではない)。
                                    # ここは get_relative_path を通してはいけない。
                                    html.A(
                                        "レポート出力 (PowerPoint)",
                                        id="export-report",
                                        href="/api/report/pptx",
                                        download="",
                                        title="全データの定型レポート。画面の絞り込みは反映されません",
                                        style={
                                            "fontSize": "12px",
                                            "padding": "6px 14px",
                                            "borderRadius": "6px",
                                            "border": "none",
                                            "backgroundColor": theme.PRIMARY,
                                            "color": "white",
                                            "cursor": "pointer",
                                            "fontFamily": theme.JP_FONT,
                                            "textDecoration": "none",
                                            "display": "inline-block",
                                        },
                                    ),
                                ],
                            ),
                        ],
                    ),
                ],
            )
        ],
    )


def render_filter_chip(文字列):
    """絞り込み条件を1つ表すタグ。"""
    return html.Span(
        文字列,
        style={
            "fontSize": "12px",
            "padding": "3px 10px",
            "borderRadius": "12px",
            "backgroundColor": "#EEF2F7",
            "color": theme.DARK,
            "border": "1px solid #DDE3EC",
        },
    )
