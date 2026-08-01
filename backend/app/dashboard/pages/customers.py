"""画面3: 顧客分析。

グラフ6つ (設計書 1.5節 の 13〜18):
    13. 顧客区分別 売上・顧客数・LTV  棒 (3指標)
    14. 売上集中度カーブ              折れ線 (対角線と比較)
    15. リピート回数別 顧客数         グループ棒
    16. 地域別 売上                   棒 (色 = 売上)
    17. 上位顧客リスト                DataTable (ソート・検索)
    18. 顧客セグメント                散布図 (契約数 × 累計売上)
"""

from dash import dash_table, html

from .. import theme
from ..components.layout import graph_card, render_page, two_column

# import しただけでコールバックが登録される。使っていないように見えるが消さないこと
from ..callbacks import customers as _customers_callbacks  # noqa: F401
from ..callbacks import filters as _filters_callbacks  # noqa: F401

PATH = "/customers"
NAME = "顧客分析"


def _上位顧客テーブル():
    """上位顧客リスト。並べ替えと絞り込みができる表。

    データはコールバックで入れるので、ここでは列の定義だけ書く。
    """
    列の定義 = [
        {"name": "順位", "id": "rank", "type": "numeric"},
        {"name": "顧客名", "id": "customer_name"},
        {"name": "区分", "id": "customer_type"},
        {"name": "地域", "id": "region"},
        {"name": "契約数", "id": "contract_count", "type": "numeric"},
        {"name": "累計売上", "id": "revenue_display"},
        {"name": "平均契約額", "id": "avg_contract_display"},
        {"name": "構成比(%)", "id": "share", "type": "numeric"},
    ]

    表 = dash_table.DataTable(
        id="table-top-customers",
        columns=列の定義,
        # 並べ替えと絞り込みはブラウザ側で行う (件数が少ないので十分)
        sort_action="native",
        filter_action="native",
        page_size=15,
        style_table={"overflowX": "auto"},
        style_cell={
            "fontFamily": theme.JP_FONT,
            "fontSize": "12px",
            "padding": "8px 10px",
            "textAlign": "left",
            "border": "1px solid #EEF0F3",
        },
        style_header={
            "backgroundColor": "#F3F5F8",
            "fontWeight": "600",
            "border": "1px solid #E2E6EC",
        },
        style_data_conditional=[
            # 法人の行を薄く色付けして、個人と見分けやすくする
            {
                "if": {"filter_query": '{customer_type} = "法人"'},
                "backgroundColor": "#FDF6EE",
            },
        ],
        style_cell_conditional=[
            {"if": {"column_id": "rank"}, "width": "60px"},
            {"if": {"column_id": "contract_count"}, "textAlign": "right"},
            {"if": {"column_id": "revenue_display"}, "textAlign": "right"},
            {"if": {"column_id": "avg_contract_display"}, "textAlign": "right"},
            {"if": {"column_id": "share"}, "textAlign": "right"},
        ],
    )

    return html.Div(
        [
            html.Div(
                "上位顧客リスト",
                style={"fontSize": "18px", "fontWeight": "600", "marginBottom": "12px"},
            ),
            表,
            html.Div(
                "列見出しで並べ替え、その下の欄で絞り込みができます。"
                "構成比は絞り込み後の全体に対する割合です。",
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "8px"},
            ),
        ],
        style={**theme.CARD_STYLE, "marginBottom": "18px"},
    )


def layout():
    中身 = [
        # --- 13. 顧客区分別の3指標 ---
        graph_card(
            "graph-customer-summary",
            説明=(
                "LTVは1顧客あたりの累計売上です。データ期間が2年ちょうどなので"
                "2年間の累計であり、生涯価値の推定ではありません。"
            ),
        ),
        # --- 14 と 15 を横に並べる ---
        two_column(
            graph_card(
                "graph-concentration",
                説明=(
                    "破線は全顧客が均等に買った場合の線です。"
                    "実線が上に膨らんでいるほど、少数の顧客に売上が集中しています。"
                ),
            ),
            graph_card(
                "graph-repeat",
                説明="契約回数で顧客を区分し、顧客区分ごとに数えています。",
            ),
        ),
        # --- 16 と 18 を横に並べる ---
        two_column(
            graph_card("graph-region", 説明="棒の色の濃さも売上の大きさを表しています。"),
            graph_card(
                "graph-customer-segment",
                説明="右上ほど「よく借りて金額も大きい」顧客です。全顧客を描いています。",
            ),
        ),
        # --- 17. 上位顧客リスト ---
        _上位顧客テーブル(),
    ]

    return render_page(中身)
