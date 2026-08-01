"""画面4 (稼働・継続) のコールバック。

延長率の要約文だけはここで組み立てる。
**数字を1つだけ出すと必ず誤読される**ので、2つの母集団を必ず並べて書く。
"""

import pandas as pd
from dash import Input, Output, callback, html

from ...db import get_connection
from ...filters import Filters
from ...services import utilization as utilization_service
from .. import theme
from ..figures import utilization as utilization_figures


def _条件に変換する(ストアの中身):
    return Filters.from_dict(ストアの中身 or {})


@callback(
    Output("graph-utilization", "figure"),
    Input("filter-store", "data"),
)
def 稼働推移を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_monthly_utilization(conn, 条件)
    finally:
        conn.close()

    return utilization_figures.稼働台数の推移(pd.DataFrame(行一覧))


@callback(
    Output("graph-extension-rate", "figure"),
    Output("extension-summary-text", "children"),
    Input("filter-store", "data"),
)
def 延長率を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        期間別 = utilization_service.get_extension_rate(conn, 条件)
        全体 = utilization_service.get_extension_summary(conn, 条件)
    finally:
        conn.close()

    fig = utilization_figures.契約期間別の延長率(pd.DataFrame(期間別))

    # --- 要約文。必ず2つの母集団を併記する ---
    if 全体["total_count"] == 0:
        return fig, "該当するデータがありません。"

    全契約の延長率 = 全体["rate_all"]
    確定分の延長率 = 全体["rate_settled"]

    確定分の文 = "確定した契約がないため算出できません"
    if 確定分の延長率 is not None:
        確定分の文 = f"{確定分の延長率:.2f}% ({全体['extended_count']:,} / {全体['settled_count']:,}件)"

    要約 = html.Div(
        [
            html.Div(
                [
                    html.Span("全契約での延長率: ", style={"color": theme.GRAY}),
                    html.B(f"{全契約の延長率:.2f}%"),
                    html.Span(
                        f" ({全体['extended_count']:,} / {全体['total_count']:,}件)",
                        style={"color": theme.GRAY},
                    ),
                ]
            ),
            html.Div(
                [
                    html.Span("返却済+延長のみでの延長率: ", style={"color": theme.GRAY}),
                    html.B(確定分の文, style={"color": theme.ACCENT}),
                ],
                style={"marginTop": "2px"},
            ),
            html.Div(
                f"うち {全体['active_count']:,}件 が契約中 (まだ結果が出ていない契約)。"
                "この分を分母に含めるかどうかで数字が変わります。",
                style={"color": theme.GRAY, "marginTop": "4px"},
            ),
        ],
        style={"fontSize": "12px", "lineHeight": "1.6"},
    )

    return fig, 要約


@callback(
    Output("graph-status", "figure"),
    Input("filter-store", "data"),
)
def ステータス構成を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_status_summary(conn, 条件)
    finally:
        conn.close()

    return utilization_figures.ステータス構成(pd.DataFrame(行一覧))


@callback(
    Output("graph-extension-category", "figure"),
    Input("filter-store", "data"),
)
def 期間カテゴリ別延長率を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_extension_by_category(conn, 条件)
    finally:
        conn.close()

    return utilization_figures.契約期間とカテゴリの延長率(pd.DataFrame(行一覧))


@callback(
    Output("graph-cohort", "figure"),
    Input("filter-store", "data"),
)
def コホートを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_cohort(conn, 条件)
    finally:
        conn.close()

    return utilization_figures.コホートの継続状況(pd.DataFrame(行一覧))
