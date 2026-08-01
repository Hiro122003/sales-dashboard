"""画面5: 併売分析。

グラフ5つ (設計書 1.5節 の 24〜28):
    24. 商品の共起行列              ヒートマップ
    25. アソシエーションルール       DataTable
    26. 併売ネットワーク図          ネットワーク (散布図 + 線)
    27. ルールの分布                散布図 (support × confidence、大きさ = lift)
    28. 契約期間別 延長率の2系列比較  グループ棒 (打ち切りの説明用)

★顧客区分の切替を必ず置く★
機材は法人のみ、個人は家具・家電のみという構造があるため、
全体で分析すると法人だけの現象が埋もれる。

★延長予測は実装していない★
03で検証した結果、ROC-AUC 約0.5 で予測不能と判明したため。
その判断の根拠を画面上でも説明する。
"""

from dash import dash_table, dcc, html

from .. import theme
from ..components.layout import graph_card, render_page, two_column

# import しただけでコールバックが登録される。使っていないように見えるが消さないこと
from ..callbacks import filters as _filters_callbacks  # noqa: F401
from ..callbacks import ml as _ml_callbacks  # noqa: F401

PATH = "/ml"
NAME = "併売分析"


def _操作パネル():
    """この画面専用の操作。共通フィルタとは別物。"""
    return html.Div(
        style={**theme.CARD_STYLE, "marginBottom": "18px"},
        children=[
            html.Div(
                style={"display": "flex", "gap": "28px", "flexWrap": "wrap"},
                children=[
                    html.Div(
                        style={"flex": "1 1 220px"},
                        children=[
                            html.Div(
                                "顧客区分",
                                style={
                                    "fontSize": "12px",
                                    "fontWeight": "600",
                                    "color": theme.GRAY,
                                    "marginBottom": "6px",
                                },
                            ),
                            dcc.RadioItems(
                                id="ml-customer-type",
                                options=[
                                    {"label": " 全体", "value": "全体"},
                                    {"label": " 個人", "value": "個人"},
                                    {"label": " 法人", "value": "法人"},
                                ],
                                value="法人",
                                inline=True,
                                style={"fontSize": "13px"},
                                inputStyle={"marginRight": "2px"},
                                labelStyle={"marginRight": "14px"},
                            ),
                        ],
                    ),
                    html.Div(
                        style={"flex": "1 1 300px"},
                        children=[
                            html.Div(
                                "最小 支持度 (min_support)",
                                style={
                                    "fontSize": "12px",
                                    "fontWeight": "600",
                                    "color": theme.GRAY,
                                    "marginBottom": "6px",
                                },
                            ),
                            dcc.Slider(
                                id="ml-min-support",
                                min=0.01,
                                max=0.15,
                                step=0.01,
                                value=0.02,
                                marks={
                                    0.01: "0.01",
                                    0.05: "0.05",
                                    0.10: "0.10",
                                    0.15: "0.15",
                                },
                                tooltip={"placement": "bottom", "always_visible": False},
                            ),
                        ],
                    ),
                    html.Div(
                        style={"flex": "1 1 300px"},
                        children=[
                            html.Div(
                                "最小 リフト (min_lift)",
                                style={
                                    "fontSize": "12px",
                                    "fontWeight": "600",
                                    "color": theme.GRAY,
                                    "marginBottom": "6px",
                                },
                            ),
                            dcc.Slider(
                                id="ml-min-lift",
                                min=1.0,
                                max=3.0,
                                step=0.1,
                                value=1.0,
                                marks={1.0: "1.0", 1.5: "1.5", 2.0: "2.0", 3.0: "3.0"},
                                tooltip={"placement": "bottom", "always_visible": False},
                            ),
                        ],
                    ),
                ],
            ),
            html.Div(
                "この画面はヘッダーの共通フィルタを使いません "
                "(期間や地域で絞ると母数が変わり、ルールの意味が変わってしまうため)。"
                "ただし一番下の延長率のグラフだけは共通フィルタに連動します。",
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "14px"},
            ),
        ],
    )


def _ルールの表():
    列の定義 = [
        {"name": "条件 (これを借りると)", "id": "antecedents"},
        {"name": "結果 (これも借りる)", "id": "consequents"},
        {"name": "支持度", "id": "support", "type": "numeric"},
        {"name": "確信度", "id": "confidence", "type": "numeric"},
        {"name": "リフト", "id": "lift", "type": "numeric"},
    ]

    表 = dash_table.DataTable(
        id="table-rules",
        columns=列の定義,
        sort_action="native",
        filter_action="native",
        page_size=12,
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
            # リフトが高い行を目立たせる
            {
                "if": {"filter_query": "{lift} >= 2", "column_id": "lift"},
                "backgroundColor": "#FDEDED",
                "fontWeight": "600",
            },
        ],
        style_cell_conditional=[
            {"if": {"column_id": "support"}, "textAlign": "right", "width": "90px"},
            {"if": {"column_id": "confidence"}, "textAlign": "right", "width": "90px"},
            {"if": {"column_id": "lift"}, "textAlign": "right", "width": "90px"},
        ],
    )

    return html.Div(
        [
            html.Div(
                "アソシエーションルール",
                style={"fontSize": "18px", "fontWeight": "600", "marginBottom": "10px"},
            ),
            html.Div(id="rule-count-text"),
            表,
            html.Div(
                "支持度 = その組み合わせが出る契約の割合 / "
                "確信度 = 条件の商品を借りた契約のうち結果の商品も借りた割合 / "
                "リフト = 偶然より何倍出やすいか。列見出しで並べ替えできます。",
                style={"fontSize": "11px", "color": theme.GRAY, "marginTop": "8px"},
            ),
        ],
        style={**theme.CARD_STYLE, "marginBottom": "18px"},
    )


def _延長予測をやらない理由():
    return html.Div(
        [
            html.B("延長予測 (二値分類) は実装していません。"),
            html.Div(
                "notebooks/03 でロジスティック回帰と RandomForest を、"
                "時系列分割・class_weight調整の上で検証しました。結果は "
                "ROC-AUC 約0.5 (コイン投げと同じ)、PR-AUC もベースラインとほぼ同じで、"
                "どの特徴量でも「延長した/しなかった」の分布が重なっていました。"
                "モデル選択やハイパーパラメータの問題ではなく、"
                "このダミーデータでは延長ステータスがほぼランダムに割り当てられているためです。",
                style={"marginTop": "6px"},
            ),
            html.Div(
                "効かないモデルを画面に出すと「それらしい数字が出ているだけ」の誤解を生むため、"
                "出さないという判断をしました。下のグラフは、"
                "そもそも延長率が契約期間と相関していない (打ち切りによる見かけだった) "
                "ことを示すものです。",
                style={"marginTop": "6px"},
            ),
        ],
        style={
            **theme.CARD_STYLE,
            "fontSize": "12px",
            "color": theme.DARK,
            "marginBottom": "18px",
            "borderLeft": f"3px solid {theme.GRAY}",
            "lineHeight": "1.7",
        },
    )


def layout():
    説明 = html.Div(
        [
            html.B("バスケットの単位は契約です。"),
            html.Div(
                "1つの契約に含まれる商品の集合を「一緒に借りられた」とみなします。"
                "同じ商品を複数借りても1回として数えます "
                "(「何個借りたか」ではなく「一緒に借りられたか」を見る手法のため)。"
                "機材は法人のみ、個人は家具・家電のみという構造があるので、"
                "顧客区分を切り替えると結果が大きく変わります。",
                style={"marginTop": "6px"},
            ),
        ],
        style={
            **theme.CARD_STYLE,
            "fontSize": "12px",
            "color": theme.DARK,
            "marginBottom": "18px",
            "borderLeft": f"3px solid {theme.GREEN}",
            "lineHeight": "1.7",
        },
    )

    中身 = [
        説明,
        _操作パネル(),
        # --- 24. 共起行列 ---
        graph_card(
            "graph-cooccurrence",
            上の要素=html.Div(id="basket-summary-text"),
            説明="対角成分 (その商品単体の出現回数) は0にしています。値が大きすぎて他が見えなくなるため。",
        ),
        # --- 26 と 27 を横に並べる ---
        two_column(
            graph_card(
                "graph-network",
                説明=(
                    "リフトの高い組み合わせを線で結んでいます。線が太いほどリフトが高く、"
                    "丸が大きいほどよく借りられる商品です。1対1のルールだけを使っています。"
                ),
            ),
            graph_card(
                "graph-rule-scatter",
                説明=(
                    "左上ほど「めったに出ないが出たときの確度は高い」ルール、"
                    "右ほどよくある組み合わせです。"
                ),
            ),
        ),
        # --- 25. ルールの表 ---
        _ルールの表(),
        # --- 延長予測をやらない理由 + 28. 打ち切りの説明 ---
        _延長予測をやらない理由(),
        graph_card(
            "graph-extension-censoring",
            説明=(
                "薄い棒が全契約 (契約中を分母に含む)、赤い棒が結果の確定した契約だけの延長率です。"
                "確定分で見ると11〜14%で横ばいになり、契約期間との相関は消えます。"
                "このグラフだけヘッダーの共通フィルタに連動します。"
            ),
        ),
    ]

    return render_page(中身)
