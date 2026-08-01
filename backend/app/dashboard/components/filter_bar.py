"""共通フィルタバー。全画面で同じものを出す。

選択肢はDBの中身から作る (services/meta.py)。コードに直書きしない。

**空リストは「絞り込みなし」を意味する。** None と混在させないこと。
"""

import pandas as pd
from dash import dcc, html

from .. import theme

# 部品のID。callbacks 側と綴りを合わせるためここにまとめる
ID_PERIOD = "filter-period"
ID_BASIS = "filter-basis"
ID_CUSTOMER_TYPE = "filter-customer-type"
ID_CATEGORY = "filter-category"
ID_REGION = "filter-region"
ID_RENTAL_MONTHS = "filter-rental-months"

FILTER_INPUT_IDS = [
    ID_PERIOD,
    ID_BASIS,
    ID_CUSTOMER_TYPE,
    ID_CATEGORY,
    ID_REGION,
    ID_RENTAL_MONTHS,
]


def 月の一覧を作る(開始, 終了):
    """"2024-04" から "2026-03" までの月を並べたリストを返す。

    期間スライダーは目盛りを整数でしか持てないので、
    「何番目の月か」と "YYYY-MM" を相互に変換するための対応表として使う。
    """
    期間 = pd.period_range(start=開始, end=終了, freq="M")

    月一覧 = []
    for 月 in 期間:
        月一覧.append(str(月))
    return 月一覧


def _ラベル(文字列):
    return html.Div(
        文字列,
        style={
            "fontSize": "12px",
            "fontWeight": "600",
            "color": theme.GRAY,
            "marginBottom": "6px",
        },
    )


def _選択肢に変換する(値一覧):
    """文字列のリストを Dropdown / Checklist の options 形式にする。"""
    選択肢 = []
    for 値 in 値一覧:
        選択肢.append({"label": str(値), "value": 値})
    return 選択肢


def render_filter_bar(選択肢):
    """フィルタバーを返す。

    引数の 選択肢 は services.meta.get_filter_options() の戻り値。
    """
    月一覧 = 月の一覧を作る(選択肢["date_min"], 選択肢["date_max"])

    # スライダーの目盛り。24ヶ月に全部ラベルを付けると潰れるので
    # 年度の変わり目 (4月) と両端だけ出す
    目盛り = {}
    for 位置, 月 in enumerate(月一覧):
        月の部分 = 月.split("-")[1]
        端である = 位置 == 0 or 位置 == len(月一覧) - 1
        年度の頭である = 月の部分 == "04"

        if 端である or 年度の頭である:
            目盛り[位置] = {"label": 月, "style": {"fontSize": "10px"}}

    枠のスタイル = {"flex": "1 1 200px", "minWidth": "180px"}

    return html.Div(
        style={**theme.CARD_STYLE, "marginBottom": "18px"},
        children=[
            html.Div(
                style={
                    "display": "flex",
                    "gap": "20px",
                    "flexWrap": "wrap",
                    "alignItems": "flex-start",
                },
                children=[
                    # --- 期間 ---
                    html.Div(
                        style={"flex": "2 1 380px", "minWidth": "320px"},
                        children=[
                            _ラベル("期間 (契約日 / 按分ベースでは計上月)"),
                            dcc.RangeSlider(
                                id=ID_PERIOD,
                                min=0,
                                max=len(月一覧) - 1,
                                step=1,
                                value=[0, len(月一覧) - 1],
                                marks=目盛り,
                                tooltip={"placement": "bottom", "always_visible": False},
                                allowCross=False,
                            ),
                        ],
                    ),
                    # --- 売上基準 ---
                    html.Div(
                        style=枠のスタイル,
                        children=[
                            _ラベル("売上基準"),
                            dcc.RadioItems(
                                id=ID_BASIS,
                                options=[
                                    {"label": " 契約ベース", "value": "contract"},
                                    {"label": " 按分ベース", "value": "accrual"},
                                ],
                                value="contract",
                                inline=True,
                                style={"fontSize": "13px"},
                                inputStyle={"marginRight": "2px"},
                                labelStyle={"marginRight": "12px"},
                            ),
                        ],
                    ),
                    # --- 顧客区分 ---
                    html.Div(
                        style=枠のスタイル,
                        children=[
                            _ラベル("顧客区分"),
                            dcc.Checklist(
                                id=ID_CUSTOMER_TYPE,
                                options=_選択肢に変換する(選択肢["customer_type"]),
                                value=[],
                                inline=True,
                                style={"fontSize": "13px"},
                                inputStyle={"marginRight": "2px"},
                                labelStyle={"marginRight": "12px"},
                            ),
                        ],
                    ),
                    # --- 商品カテゴリ ---
                    html.Div(
                        style=枠のスタイル,
                        children=[
                            _ラベル("商品カテゴリ"),
                            dcc.Dropdown(
                                id=ID_CATEGORY,
                                options=_選択肢に変換する(選択肢["category"]),
                                value=[],
                                multi=True,
                                placeholder="すべて",
                                style={"fontSize": "13px"},
                            ),
                        ],
                    ),
                    # --- 地域 ---
                    html.Div(
                        style=枠のスタイル,
                        children=[
                            _ラベル("地域"),
                            dcc.Dropdown(
                                id=ID_REGION,
                                options=_選択肢に変換する(選択肢["region"]),
                                value=[],
                                multi=True,
                                placeholder="すべて",
                                style={"fontSize": "13px"},
                            ),
                        ],
                    ),
                    # --- 契約期間 ---
                    html.Div(
                        style={"flex": "1 1 260px", "minWidth": "240px"},
                        children=[
                            _ラベル("契約期間 (月)"),
                            dcc.Checklist(
                                id=ID_RENTAL_MONTHS,
                                options=_選択肢に変換する(選択肢["rental_months"]),
                                value=[],
                                inline=True,
                                style={"fontSize": "13px"},
                                inputStyle={"marginRight": "2px"},
                                labelStyle={"marginRight": "10px"},
                            ),
                        ],
                    ),
                ],
            ),
            # カテゴリを選ぶと配送料が売上から外れる。
            # 数字が変わる理由が分からなくならないよう、常に注意書きを出しておく
            html.Div(
                "カテゴリで絞り込むと、売上から配送料 (契約単位の費目) が外れます。",
                style={
                    "fontSize": "11px",
                    "color": theme.GRAY,
                    "marginTop": "12px",
                },
            ),
        ],
    )
