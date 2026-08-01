"""画面の骨組み。全画面をこの形で組み立てる。

31個のグラフを同じ構造で並べるために、
「ヘッダー → フィルタバー → カードに載ったグラフ」の形をここに固定する。
"""

from dash import dcc, html

from .. import theme


def graph_card(グラフID, 説明=None, 注記ID=None, 上の要素=None):
    """グラフ1つぶんのカード。

    グラフID … dcc.Graph の id
    説明     … グラフの下に出す固定の説明文 (読み方の注意など)
    注記ID   … コールバックで内容を差し込む欄が要るときに指定する
    上の要素 … グラフの上に置きたい要素 (要約文など)
    """
    中身 = []

    if 上の要素 is not None:
        中身.append(上の要素)

    中身.append(dcc.Graph(id=グラフID, config={"displayModeBar": False}))

    if 説明:
        中身.append(
            html.Div(
                説明,
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "4px"},
            )
        )

    if 注記ID:
        中身.append(
            html.Div(
                id=注記ID,
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "4px"},
            )
        )

    return html.Div(中身, style={**theme.CARD_STYLE, "marginBottom": "18px"})


def two_column(左, 右):
    """2つの要素を横に並べる。画面が狭ければ縦に折り返す。"""
    return html.Div(
        [左, 右],
        style={
            "display": "grid",
            "gridTemplateColumns": "repeat(auto-fit, minmax(420px, 1fr))",
            "gap": "18px",
        },
    )


def render_page(中身):
    """ページの中身を返す。

    ★ヘッダーとフィルタバーはここに含めない。★
    それらは dashboard/app.py がアプリ全体で1つだけ作る。
    ページごとに作ると画面移動のたびに作り直され、
    絞り込み条件が初期値に戻ってしまうため (全画面で共有できなくなる)。
    """
    return html.Div(style=theme.CONTENT_STYLE, children=中身)
