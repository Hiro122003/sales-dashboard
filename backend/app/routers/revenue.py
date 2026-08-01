"""売上まわりのエンドポイント。

集計は services/revenue.py にある。ここは受け取って詰め替えるだけ。
"""

from fastapi import APIRouter, Depends

from ..db import get_db
from ..schemas import (
    Basis,
    FiscalMonthlyRow,
    FiscalSummaryRow,
    KpiResponse,
    MonthlyRevenuePoint,
    RevenueBreakdownPoint,
    WaterfallRow,
)
from ..services import revenue
from .deps import get_filters, モデルに詰め替える

router = APIRouter(prefix="/api", tags=["revenue"])


@router.get("/kpi", response_model=KpiResponse, summary="KPIカード用の指標")
def kpi(f=Depends(get_filters), conn=Depends(get_db)):
    """画面上部のKPIカードに出す指標をまとめて返す。

    **recurring_ratio / initial_ratio の読み方に注意。**
    按分は契約期間ぶん未来 (最長2029-02) まで伸びるため、
    期間を指定しないと 94.0% / 6.0%、
    データ期間 (2024-04〜2026-03) を指定すると 89.5% / 10.5% になる。
    どちらの期間で割ったかは ratio_period に入れて返す。

    **shipping_included が false のとき**、total_revenue に配送料は入っていない
    (カテゴリで絞り込むと商品別の集計になるため)。
    """
    return KpiResponse.model_validate(revenue.get_kpi(conn, f))


@router.get(
    "/revenue/monthly",
    response_model=list[MonthlyRevenuePoint],
    summary="月次売上 (契約ベース / 按分ベース)",
)
def monthly(
    basis: Basis = Basis.contract,
    f=Depends(get_filters),
    conn=Depends(get_db),
):
    """月次売上。basis で意味が変わる。

    contract (契約ベース) … 契約日にその契約の総額を全額計上する。受注高
    accrual  (按分ベース) … 契約期間の各月に月額を配分する。認識売上

    期間を指定しなければ、どちらも合計は 2,009,825,000円 で一致する。
    ただし契約ベースは2026-03で終わり、按分ベースは2029-02まで続く。
    """
    行一覧 = revenue.get_monthly_revenue(conn, f, basis=basis.value)
    return モデルに詰め替える(MonthlyRevenuePoint, 行一覧)


@router.get(
    "/revenue/breakdown",
    response_model=list[RevenueBreakdownPoint],
    summary="認識売上の内訳 (月額 vs 初期費用)",
)
def breakdown(f=Depends(get_filters), conn=Depends(get_db)):
    """月ごとの月額と初期費用。積み上げ棒グラフ用。

    按分ベース専用。契約ベースには「その月の月額」という概念が無いため。
    初期費用 (取付費 + 配送料) は契約の初月にだけ立つ。
    """
    行一覧 = revenue.get_revenue_breakdown(conn, f)
    return モデルに詰め替える(RevenueBreakdownPoint, 行一覧)


@router.get(
    "/revenue/fiscal", response_model=list[FiscalSummaryRow], summary="年度別の売上"
)
def fiscal(f=Depends(get_filters), conn=Depends(get_db)):
    """年度別の売上と契約数。年度は4月始まり。"""
    行一覧 = revenue.get_fiscal_summary(conn, f)
    return モデルに詰め替える(FiscalSummaryRow, 行一覧)


@router.get(
    "/revenue/fiscal-monthly",
    response_model=list[FiscalMonthlyRow],
    summary="年度 × 月 の売上",
)
def fiscal_monthly(f=Depends(get_filters), conn=Depends(get_db)):
    """前年同月比の折れ線と、年度×月のヒートマップで使う。

    fiscal_month は年度内の並び順 (4月=1 … 3月=12)。
    暦の月順に並べると年度の途中で切れるので、こちらで並べ替える。
    """
    行一覧 = revenue.get_fiscal_monthly(conn, f)
    return モデルに詰め替える(FiscalMonthlyRow, 行一覧)


@router.get(
    "/revenue/waterfall",
    response_model=list[WaterfallRow],
    summary="FY2024→FY2025 の増減分解",
)
def waterfall(f=Depends(get_filters), conn=Depends(get_db)):
    """年度間の増減をカテゴリ別に分解する。ウォーターフォール用。

    配送料はカテゴリに按分せず、単独の項目として並べる
    (按分すると元データに無い情報を作ることになるため)。
    """
    行一覧 = revenue.get_fiscal_waterfall(conn, f)
    return モデルに詰め替える(WaterfallRow, 行一覧)
