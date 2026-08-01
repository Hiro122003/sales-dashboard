"""画面5 (併売分析) のコールバック。

★この画面は共通フィルタ (filter-store) を使わない★
併売分析は「顧客区分」と「min_support / min_lift」だけで決まる。
期間や地域で絞ると母数が変わってルールの意味が変わってしまうため、
この画面専用の操作だけを入力にしている。

グラフ28 (契約期間別の延長率) だけは共通フィルタに連動させる。
こちらは打ち切りの説明用で、他の画面と同じ数字を見せる必要があるため。
"""

import pandas as pd
from dash import Input, Output, callback, html

from ...db import get_connection
from ...filters import Filters
from ...services import ml as ml_service
from ...services import utilization as utilization_service
from .. import theme
from ..figures import ml as ml_figures
from ..figures import utilization as utilization_figures

# 表に出すルールの件数。4,914件すべては多すぎるので上位だけ出す
表に出す件数 = 200


def _区分を正規化する(選択):
    """「全体」は None (絞り込みなし) にする。"""
    if 選択 in (None, "", "全体"):
        return None
    return 選択


@callback(
    Output("graph-cooccurrence", "figure"),
    Output("basket-summary-text", "children"),
    Input("ml-customer-type", "value"),
)
def 共起行列を更新する(区分の選択):
    区分 = _区分を正規化する(区分の選択)

    conn = get_connection()
    try:
        共起 = ml_service.get_cooccurrence(conn, 区分)
        概要 = ml_service.get_basket_summary(conn, 区分)
    finally:
        conn.close()

    fig = ml_figures.共起行列(共起)

    説明 = html.Div(
        [
            html.Span(f"対象: {区分の選択}　"),
            html.B(f"{概要['contract_count']:,}契約"),
            html.Span(f" / 扱う商品 {概要['product_count']}種 / "),
            html.Span(f"1契約あたり平均 {概要['avg_products']:.2f}商品"),
        ],
        style={"fontSize": "12px", "color": theme.DARK, "marginBottom": "8px"},
    )

    return fig, 説明


@callback(
    Output("graph-rule-scatter", "figure"),
    Output("graph-network", "figure"),
    Output("table-rules", "data"),
    Output("rule-count-text", "children"),
    Input("ml-customer-type", "value"),
    Input("ml-min-support", "value"),
    Input("ml-min-lift", "value"),
)
def ルールを更新する(区分の選択, min_support, min_lift):
    区分 = _区分を正規化する(区分の選択)

    conn = get_connection()
    try:
        ルール一覧 = ml_service.get_rules(conn, 区分, min_support, min_lift)
        共起 = ml_service.get_cooccurrence(conn, 区分)

        # 散布図は区分を分けて色で見せたいので、全体表示のときは個人・法人に分ける
        if 区分 is None:
            散布図用 = ml_service.get_rule_scatter(conn, None, min_support, min_lift)
        else:
            散布図用 = []
            for ルール in ルール一覧:
                コピー = dict(ルール)
                コピー["customer_type"] = 区分
                散布図用.append(コピー)
    finally:
        conn.close()

    # ネットワーク図に渡す「商品ごとの出現回数」
    単体の出現回数 = {}
    for 番号, 商品 in enumerate(共起["products"]):
        単体の出現回数[商品] = 共起["single_counts"][番号]

    散布図 = ml_figures.ルールの分布(散布図用)
    ネットワーク = ml_figures.併売ネットワーク(ルール一覧, 単体の出現回数)

    # --- 表の行を作る ---
    表の行 = []
    for ルール in ルール一覧[:表に出す件数]:
        表の行.append(
            {
                "antecedents": ルール["antecedents"],
                "consequents": ルール["consequents"],
                "support": round(ルール["support"], 4),
                "confidence": round(ルール["confidence"], 4),
                "lift": round(ルール["lift"], 3),
            }
        )

    件数の説明 = html.Div(
        [
            html.Span("抽出されたルール: "),
            html.B(f"{len(ルール一覧):,}件"),
            html.Span(f"　(表にはリフト上位 {min(len(ルール一覧), 表に出す件数)}件 を表示)"),
        ],
        style={"fontSize": "12px", "color": theme.DARK, "marginBottom": "8px"},
    )

    return 散布図, ネットワーク, 表の行, 件数の説明


@callback(
    Output("graph-extension-censoring", "figure"),
    Input("filter-store", "data"),
)
def 打ち切りの比較を更新する(ストアの中身):
    """グラフ28。契約期間別の延長率を2系列で並べる。

    画面4と同じ図をあえてもう一度出している。
    この画面は分析手法の説明が主題なので、
    「延長予測をやらなかった理由」の裏付けとして必要なため。
    """
    条件 = Filters.from_dict(ストアの中身 or {})

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_extension_rate(conn, 条件)
    finally:
        conn.close()

    return utilization_figures.契約期間別の延長率(pd.DataFrame(行一覧))
