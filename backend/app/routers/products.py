"""商品まわりのエンドポイント。

**このルーターが返す売上はすべて line_total のみで、配送料を含まない。**
配送料は契約単位の費目で商品に紐づかないため。
3カテゴリを足しても総売上 (20.1億) にはならず 19.78億になる。差が配送料。
"""

from fastapi import APIRouter, Depends

from ..db import get_db
from ..schemas import (
    AbcRow,
    CategoryByCustomerTypeRow,
    CategoryRevenueRow,
    ProductMasterRow,
    ProductMonthlyRow,
    ProductScatterRow,
)
from ..services import products
from .deps import get_filters, モデルに詰め替える

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("/abc", response_model=list[AbcRow], summary="商品別 ABC分析")
def abc(f=Depends(get_filters), conn=Depends(get_db)):
    """売上の多い順に並べ、累積構成比80%までをA、95%までをB、残りをCとする。

    パレート図 (棒 + 累積線) 用。
    """
    return モデルに詰め替える(AbcRow, products.get_abc(conn, f))


@router.get("/category", response_model=list[CategoryRevenueRow], summary="カテゴリ別 売上")
def category(f=Depends(get_filters), conn=Depends(get_db)):
    """カテゴリ別の売上と明細数。

    **機材は明細数14%で売上46%。** 件数と金額で順位が逆転するので、
    revenue_share と item_share を両方返す。
    """
    return モデルに詰め替える(CategoryRevenueRow, products.get_category_revenue(conn, f))


@router.get(
    "/category-by-customer-type",
    response_model=list[CategoryByCustomerTypeRow],
    summary="顧客区分 × カテゴリ",
)
def category_by_customer_type(f=Depends(get_filters), conn=Depends(get_db)):
    """積み上げ棒グラフ用。

    機材は法人にしか現れず、個人は家具・家電だけになる。
    組み合わせが欠けているのはデータの構造上そうなっているためで、正常。
    """
    行一覧 = products.get_category_by_customer_type(conn, f)
    return モデルに詰め替える(CategoryByCustomerTypeRow, 行一覧)


@router.get("/scatter", response_model=list[ProductScatterRow], summary="商品別 売上 × 数量")
def scatter(f=Depends(get_filters), conn=Depends(get_db)):
    """散布図用。バブルの大きさに明細数を使う。"""
    return モデルに詰め替える(ProductScatterRow, products.get_product_scatter(conn, f))


@router.get("/monthly", response_model=list[ProductMonthlyRow], summary="商品 × 月 の売上")
def monthly(f=Depends(get_filters), conn=Depends(get_db)):
    """ヒートマップ用。契約ベース (契約日の月に計上)。"""
    return モデルに詰め替える(ProductMonthlyRow, products.get_product_monthly(conn, f))


@router.get("/master", response_model=list[ProductMasterRow], summary="商品マスタ")
def master(conn=Depends(get_db)):
    """商品マスタ (22件)。単価の下限・上限が入っている。フィルタの影響を受けない。"""
    return モデルに詰め替える(ProductMasterRow, products.get_product_master(conn))
