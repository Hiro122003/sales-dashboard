"""画面1: 売上サマリー。

グラフ6つ (設計書 1.5節 の 1〜6):
    1. KPIカード群              指標カード
    2. 月次売上 (基準の切替)     棒 + 折れ線 (2軸)
    3. 認識売上の内訳            積み上げ棒
    4. 年度別 月次推移           折れ線
    5. 年度 × 月 のヒートマップ  ヒートマップ
    6. FY2024→FY2025 の増減分解  ウォーターフォール
"""

from dash import html

from ..components.layout import graph_card, render_page, two_column

# import しただけでコールバックが登録される。使っていないように見えるが消さないこと
from ..callbacks import filters as _filters_callbacks  # noqa: F401
from ..callbacks import revenue as _revenue_callbacks  # noqa: F401

PATH = "/revenue"
NAME = "売上サマリー"


def layout():
    中身 = [
        # --- 1. KPIカード群 (中身はコールバックで入れる) ---
        html.Div(id="kpi-cards"),
        # --- 2. 月次売上 ---
        graph_card(
            "graph-monthly-revenue",
            説明=(
                "棒が選択中の基準、折れ線がもう一方の基準 (右軸) です。"
                "契約ベースは契約日に総額を全額計上し、按分ベースは契約期間の各月に配分します。"
            ),
            注記ID="monthly-revenue-note",
        ),
        # --- 3. 認識売上の内訳 ---
        graph_card(
            "graph-revenue-breakdown",
            説明="按分ベース。初期費用 (取付費 + 配送料) は契約の初月にだけ計上されます。",
        ),
        # --- 4 と 5 を横に並べる ---
        two_column(
            graph_card(
                "graph-fiscal-monthly",
                説明="年度内の並び (4月始まり) で重ねています。",
            ),
            graph_card(
                "graph-fiscal-heatmap",
                説明="濃いほど売上が大きい月です。",
            ),
        ),
        # --- 6. 増減分解 ---
        graph_card(
            "graph-fiscal-waterfall",
            説明=(
                "カテゴリ別の増減は明細計のみで算出しています。"
                "配送料は契約単位の費目なのでカテゴリに按分せず、単独の項目として並べています。"
            ),
        ),
    ]

    return render_page(中身)
