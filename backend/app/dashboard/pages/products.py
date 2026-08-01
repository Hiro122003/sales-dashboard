"""画面2: 商品分析。

グラフ6つ (設計書 1.5節 の 7〜12):
    7.  商品別 ABC分析            パレート図 (棒 + 累積線)
    8.  カテゴリ別 売上構成        ドーナツ
    9.  顧客区分 × カテゴリ        積み上げ棒
    10. 商品別 売上 × 数量         散布図 (バブル = 明細数)
    11. カテゴリ別 稼働台数の推移   積み上げエリア
    12. 商品 × 月 の売上ヒートマップ ヒートマップ

**この画面の売上はすべて明細計のみで配送料を含まない。**
"""

from dash import html

from .. import theme
from ..components.layout import graph_card, render_page, two_column

# import しただけでコールバックが登録される。使っていないように見えるが消さないこと
from ..callbacks import filters as _filters_callbacks  # noqa: F401
from ..callbacks import products as _products_callbacks  # noqa: F401

PATH = "/products"
NAME = "商品分析"


def layout():
    注意書き = html.Div(
        "この画面の売上はすべて明細計 (line_total) で、配送料を含みません。"
        "配送料は契約単位の費目で商品に紐づかないため、按分もしていません。"
        "そのため3カテゴリを合計しても総売上には届かず、差の 31,417,100円 が配送料です。",
        style={
            **theme.CARD_STYLE,
            "fontSize": "12px",
            "color": theme.DARK,
            "marginBottom": "18px",
            "borderLeft": f"3px solid {theme.SUB}",
        },
    )

    中身 = [
        注意書き,
        # --- 7. ABC分析 ---
        graph_card(
            "graph-abc",
            説明=(
                "売上の多い順に並べ、累積構成比80%までをA、95%までをBとしています。"
                "棒の色がABCランクです。"
            ),
        ),
        # --- 8 と 9 を横に並べる ---
        two_column(
            graph_card(
                "graph-category-donut",
                説明="中央の金額は明細計の合計です (配送料を含みません)。",
            ),
            graph_card(
                "graph-category-by-customer",
                説明="機材は法人にしか積まれません。個人は家具・家電のみ扱います。",
            ),
        ),
        # --- 10. 散布図 ---
        graph_card(
            "graph-product-scatter",
            説明=(
                "右下ほど「数は出るが単価が安い」、左上ほど「数は少ないが高額」商品です。"
                "機材が少数で高額な位置に集まります。"
            ),
        ),
        # --- 11. 稼働台数 ---
        graph_card(
            "graph-category-utilization",
            説明="金額ではなく台数です。契約が動いている月にその契約の数量を数えています。",
        ),
        # --- 12. ヒートマップ ---
        graph_card(
            "graph-product-heatmap",
            説明="商品は売上の多い順に上から並べています。契約日の月に計上する契約ベースです。",
        ),
    ]

    return render_page(中身)
