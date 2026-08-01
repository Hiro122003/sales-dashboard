"""画面4: 稼働・継続。

グラフ5つ (設計書 1.5節 の 19〜23):
    19. 稼働台数・稼働契約数の推移   エリア + 折れ線 (2軸)
    20. 契約期間別 延長率            棒 (2系列)
    21. ステータス構成               ドーナツ
    22. 契約期間 × カテゴリ の延長率  ヒートマップ
    23. 契約月別コホートの継続状況    ヒートマップ

★この画面の要点は「延長率には打ち切りがある」こと★
36ヶ月契約は422件すべてが契約中で、データ期間内に1件も終わっていない。
延長率0%は「延長しなかった」ではなく「まだ分からない」。
そのため延長率は必ず2つの母集団を並べて出す。
"""

from dash import html

from .. import theme
from ..components.layout import graph_card, render_page, two_column

# import しただけでコールバックが登録される。使っていないように見えるが消さないこと
from ..callbacks import filters as _filters_callbacks  # noqa: F401
from ..callbacks import utilization as _utilization_callbacks  # noqa: F401

PATH = "/utilization"
NAME = "稼働・継続"


def layout():
    打ち切りの説明 = html.Div(
        [
            html.B("延長率を読むときの注意 — このデータには打ち切り (censoring) があります。"),
            html.Div(
                "契約期間が長いほど延長率が低く見えますが、これは見かけの現象です。"
                "36ヶ月契約は422件すべてが「契約中」で、データ期間内に1件も終わっていません。"
                "延長率0%は「延長しなかった」ではなく「まだ分からない」を意味します。"
                "結果が確定した契約 (返却済 + 延長) だけで見ると11〜14%でほぼ横ばいになり、"
                "契約期間との相関は消えます。",
                style={"marginTop": "6px"},
            ),
        ],
        style={
            **theme.CARD_STYLE,
            "fontSize": "12px",
            "color": theme.DARK,
            "marginBottom": "18px",
            "borderLeft": f"3px solid {theme.ACCENT}",
            "lineHeight": "1.7",
        },
    )

    中身 = [
        打ち切りの説明,
        # --- 19. 稼働推移 ---
        graph_card(
            "graph-utilization",
            説明=(
                "左軸が台数、右軸が契約数です。1契約に複数の明細があるため、"
                "台数のほうが常に大きくなります。"
            ),
        ),
        # --- 20. 契約期間別 延長率 (2系列) ---
        graph_card(
            "graph-extension-rate",
            上の要素=html.Div(
                id="extension-summary-text",
                style={"marginBottom": "10px"},
            ),
            説明=(
                "薄い棒が全契約 (契約中を分母に含む)、赤い棒が結果の確定した契約だけの延長率です。"
                "36ヶ月は確定した契約が1件も無いため、赤い棒がありません (0%ではありません)。"
            ),
        ),
        # --- 21 と 22 を横に並べる ---
        two_column(
            graph_card(
                "graph-status",
                説明="「契約中」の割合が大きいほど、延長率は未確定分を多く含みます。",
            ),
            graph_card(
                "graph-extension-category",
                説明=(
                    "結果が確定した契約だけで算出しています。"
                    "1契約が複数カテゴリを持つ場合は各カテゴリで数えるため、"
                    "契約数の合計は全契約数を超えます。"
                ),
            ),
        ),
        # --- 23. コホート ---
        graph_card(
            "graph-cohort",
            説明=(
                "その月に始まった契約が、経過月ごとに何件動いているかの割合です。"
                "契約は期間いっぱい動くため、1/3/6/12/24/36ヶ月の区切りで階段状に落ちます。"
            ),
        ),
    ]

    return render_page(中身)
