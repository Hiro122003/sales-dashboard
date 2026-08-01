"""画面3 (顧客分析) のコールバック。

上位顧客リストだけは図ではなく DataTable なので、
figures ではなくここで行データを整えて渡す。
"""

import pandas as pd
from dash import Input, Output, callback

from ...db import get_connection
from ...filters import Filters
from ...services import customers as customers_service
from .. import theme
from ..figures import customers as customers_figures

# 上位顧客リストに出す件数
TOP_N = 30


def _条件に変換する(ストアの中身):
    return Filters.from_dict(ストアの中身 or {})


@callback(
    Output("graph-customer-summary", "figure"),
    Input("filter-store", "data"),
)
def 顧客区分別を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = customers_service.get_customer_summary(conn, 条件)
    finally:
        conn.close()

    return customers_figures.顧客区分別の3指標(pd.DataFrame(行一覧))


@callback(
    Output("graph-concentration", "figure"),
    Input("filter-store", "data"),
)
def 集中度カーブを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = customers_service.get_concentration(conn, 条件)
    finally:
        conn.close()

    return customers_figures.売上集中度カーブ(pd.DataFrame(行一覧))


@callback(
    Output("graph-repeat", "figure"),
    Input("filter-store", "data"),
)
def リピートを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = customers_service.get_repeat(conn, 条件)
    finally:
        conn.close()

    return customers_figures.リピート回数別の顧客数(pd.DataFrame(行一覧))


@callback(
    Output("graph-region", "figure"),
    Input("filter-store", "data"),
)
def 地域別を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = customers_service.get_region_revenue(conn, 条件)
    finally:
        conn.close()

    return customers_figures.地域別売上(pd.DataFrame(行一覧))


@callback(
    Output("graph-customer-segment", "figure"),
    Input("filter-store", "data"),
)
def 顧客セグメントを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        # 散布図には全顧客を出す (上位だけだと分布が見えない)
        行一覧 = customers_service.get_top_customers(conn, 条件, n=None)
    finally:
        conn.close()

    return customers_figures.顧客セグメント(pd.DataFrame(行一覧))


@callback(
    Output("table-top-customers", "data"),
    Input("filter-store", "data"),
)
def 上位顧客リストを更新する(ストアの中身):
    """DataTable に渡す行データを作る。

    金額は読みやすい形に整えてから渡す。
    並べ替えは DataTable 側の機能に任せるので、数値のままの列も一緒に持たせる。
    """
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = customers_service.get_top_customers(conn, 条件, n=TOP_N)
    finally:
        conn.close()

    表の行 = []
    for 行 in 行一覧:
        表の行.append(
            {
                "rank": 行["rank"],
                "customer_name": 行["customer_name"],
                "customer_type": 行["customer_type"],
                "region": 行["region"],
                "contract_count": 行["contract_count"],
                "revenue": 行["revenue"],
                "revenue_display": theme.format_yen(行["revenue"]),
                "avg_contract_display": theme.format_yen(行["avg_contract"]),
                "share": round(行["share"], 2),
            }
        )

    return 表の行
