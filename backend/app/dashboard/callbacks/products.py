"""画面2 (商品分析) のコールバック。

集計は services/products.py と services/utilization.py が持つ。ここでは呼ぶだけ。
"""

import pandas as pd
from dash import Input, Output, callback

from ...db import get_connection
from ...filters import Filters
from ...services import products as products_service
from ...services import utilization as utilization_service
from ..figures import products as products_figures


def _条件に変換する(ストアの中身):
    return Filters.from_dict(ストアの中身 or {})


@callback(
    Output("graph-abc", "figure"),
    Input("filter-store", "data"),
)
def ABC分析を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = products_service.get_abc(conn, 条件)
    finally:
        conn.close()

    return products_figures.ABC分析(pd.DataFrame(行一覧))


@callback(
    Output("graph-category-donut", "figure"),
    Input("filter-store", "data"),
)
def カテゴリ構成を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = products_service.get_category_revenue(conn, 条件)
    finally:
        conn.close()

    return products_figures.カテゴリ別売上構成(pd.DataFrame(行一覧))


@callback(
    Output("graph-category-by-customer", "figure"),
    Input("filter-store", "data"),
)
def 顧客区分別カテゴリを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = products_service.get_category_by_customer_type(conn, 条件)
    finally:
        conn.close()

    return products_figures.顧客区分とカテゴリ(pd.DataFrame(行一覧))


@callback(
    Output("graph-product-scatter", "figure"),
    Input("filter-store", "data"),
)
def 商品散布図を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = products_service.get_product_scatter(conn, 条件)
    finally:
        conn.close()

    return products_figures.商品の売上と数量(pd.DataFrame(行一覧))


@callback(
    Output("graph-category-utilization", "figure"),
    Input("filter-store", "data"),
)
def カテゴリ別稼働台数を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = utilization_service.get_category_utilization(conn, 条件)
    finally:
        conn.close()

    return products_figures.カテゴリ別の稼働台数(pd.DataFrame(行一覧))


@callback(
    Output("graph-product-heatmap", "figure"),
    Input("filter-store", "data"),
)
def 商品月次ヒートマップを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = products_service.get_product_monthly(conn, 条件)
    finally:
        conn.close()

    return products_figures.商品と月のヒートマップ(pd.DataFrame(行一覧))
