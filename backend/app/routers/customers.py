"""顧客まわりのエンドポイント。"""

from fastapi import APIRouter, Depends, Query

from ..db import get_db
from ..schemas import (
    ConcentrationPoint,
    CustomerSummaryRow,
    RegionRow,
    RepeatRow,
    TopCustomerRow,
)
from ..services import customers
from .deps import get_filters, モデルに詰め替える

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("/summary", response_model=list[CustomerSummaryRow], summary="顧客区分別の売上・LTV")
def summary(f=Depends(get_filters), conn=Depends(get_db)):
    """個人 / 法人ごとの顧客数・契約数・売上・LTV。

    **法人18社で売上の79%を占める。** 顧客数と売上の偏りが大きい。
    ltv はデータ期間 (2年) の累計売上であり、生涯価値の推定ではない。
    """
    return モデルに詰め替える(CustomerSummaryRow, customers.get_customer_summary(conn, f))


@router.get("/top", response_model=list[TopCustomerRow], summary="上位顧客")
def top(
    n: int = Query(20, ge=1, le=1000, description="返す件数"),
    f=Depends(get_filters),
    conn=Depends(get_db),
):
    """売上上位の顧客。DataTable と散布図で使う。

    share と rank は上位n件に切る前の全体に対する値なので、
    n を変えても同じ顧客の値は変わらない。
    """
    return モデルに詰め替える(TopCustomerRow, customers.get_top_customers(conn, f, n=n))


@router.get("/concentration", response_model=list[ConcentrationPoint], summary="売上集中度カーブ")
def concentration(f=Depends(get_filters), conn=Depends(get_db)):
    """上位何%の顧客で売上の何%を占めるか。

    完全に均等なら customer_share と revenue_share が一致して対角線になる。
    実際は**上位10顧客 (3.1%) で69.9%** と極端に偏る。
    """
    return モデルに詰め替える(ConcentrationPoint, customers.get_concentration(conn, f))


@router.get("/repeat", response_model=list[RepeatRow], summary="リピート回数別の顧客数")
def repeat(f=Depends(get_filters), conn=Depends(get_db)):
    """契約回数で顧客を区分し、顧客区分別に数える。グループ棒グラフ用。"""
    return モデルに詰め替える(RepeatRow, customers.get_repeat(conn, f))


@router.get("/region", response_model=list[RegionRow], summary="地域別 売上")
def region(f=Depends(get_filters), conn=Depends(get_db)):
    """都道府県別の売上。10地域。"""
    return モデルに詰め替える(RegionRow, customers.get_region_revenue(conn, f))
