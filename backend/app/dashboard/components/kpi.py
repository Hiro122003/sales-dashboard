"""KPIカード。画面1の先頭に並べる指標。"""

from dash import html

from .. import theme


def render_card(見出し, 主の値, 補足=None, 注記=None, 強調色=None):
    """KPIカードを1枚返す。

    見出し … 指標の名前
    主の値 … 大きく出す値 (文字列に整形済みのもの)
    補足   … 値の下に小さく出す内訳など
    注記   … さらに小さく出す但し書き (どの期間の数字か、など)
    """
    色 = 強調色 or theme.DARK

    中身 = [
        html.Div(
            見出し,
            style={"fontSize": "12px", "color": theme.GRAY, "marginBottom": "6px"},
        ),
        html.Div(
            主の値,
            style={"fontSize": "24px", "fontWeight": "700", "color": 色, "lineHeight": "1.2"},
        ),
    ]

    if 補足:
        中身.append(
            html.Div(
                補足,
                style={"fontSize": "12px", "color": theme.DARK, "marginTop": "6px"},
            )
        )

    if 注記:
        中身.append(
            html.Div(
                注記,
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "4px"},
            )
        )

    return html.Div(中身, style={**theme.CARD_STYLE, "flex": "1 1 200px", "minWidth": "190px"})


def render_card_row(カード一覧):
    """カードを横に並べる。画面が狭ければ折り返す。"""
    return html.Div(
        カード一覧,
        style={
            "display": "flex",
            "gap": "14px",
            "flexWrap": "wrap",
            "marginBottom": "18px",
        },
    )
