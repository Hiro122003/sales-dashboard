"""稼働・継続まわりのエンドポイント。

延長率は必ず2つの母集団 (rate_all / rate_settled) を返す。
片方だけを画面に出すと打ち切りによる誤読を招くため。
"""

from fastapi import APIRouter, Depends

from ..db import get_db
from ..schemas import (
    CategoryUtilizationPoint,
    CohortPoint,
    ExtensionByCategoryRow,
    ExtensionRateRow,
    ExtensionSummary,
    StatusSummaryRow,
    UtilizationPoint,
)
from ..services import utilization
from .deps import get_filters, モデルに詰め替える

router = APIRouter(prefix="/api", tags=["utilization"])


@router.get(
    "/utilization/monthly",
    response_model=list[UtilizationPoint],
    summary="稼働台数・稼働契約数の推移",
)
def monthly(f=Depends(get_filters), conn=Depends(get_db)):
    """月ごとに何台・何契約が動いているか。エリア + 折れ線 (2軸) 用。

    契約は期間いっぱい動く前提。金額は見ないので按分の数字とは無関係。
    期間を指定しなければ2029-02まで伸びる (契約期間ぶん先まで動くため)。
    """
    return モデルに詰め替える(UtilizationPoint, utilization.get_monthly_utilization(conn, f))


@router.get(
    "/utilization/category",
    response_model=list[CategoryUtilizationPoint],
    summary="カテゴリ別 稼働台数の推移",
)
def category(f=Depends(get_filters), conn=Depends(get_db)):
    """積み上げエリア用。カテゴリ別の合計は全体の稼働台数と一致する。"""
    行一覧 = utilization.get_category_utilization(conn, f)
    return モデルに詰め替える(CategoryUtilizationPoint, 行一覧)


@router.get("/utilization/cohort", response_model=list[CohortPoint], summary="契約月別コホート")
def cohort(f=Depends(get_filters), conn=Depends(get_db)):
    """その月に始まった契約が、経過月ごとに何件動いているか。ヒートマップ用。

    契約は期間いっぱい動くので、曲線の形は契約期間の構成で決まる。
    """
    return モデルに詰め替える(CohortPoint, utilization.get_cohort(conn, f))


@router.get("/status/summary", response_model=list[StatusSummaryRow], summary="ステータス構成")
def status_summary(f=Depends(get_filters), conn=Depends(get_db)):
    """返却済 / 契約中 / 延長 の構成。ドーナツ用。

    **「契約中」の割合を必ず見せること。** ここが大きいほど、
    延長率は結果がまだ出ていない契約を多く含んでいることになる。
    """
    return モデルに詰め替える(StatusSummaryRow, utilization.get_status_summary(conn, f))


@router.get(
    "/status/extension",
    response_model=list[ExtensionRateRow],
    summary="契約期間別の延長率 (2系列)",
)
def extension(f=Depends(get_filters), conn=Depends(get_db)):
    """★このデータには打ち切り (censoring) がある★

    rate_all     … 延長 / 全契約           (まだ結果の出ていない契約中を分母に含む)
    rate_settled … 延長 / (返却済 + 延長)   (結果が確定した契約だけ)

    rate_all だけ見ると「契約期間が長いほど延長率が低い」(13.2% → 0%) に見えるが、
    これは見かけの現象。**36ヶ月契約は422件すべてが契約中で、1件も終わっていない。**
    rate_settled で見ると11〜14%で横ばいになり、相関は消える。

    36ヶ月の rate_settled は **null** を返す。0% と表示してはいけない
    (「延長しなかった」ではなく「まだ分からない」)。

    画面では2系列を必ず並べて出すこと。
    """
    return モデルに詰め替える(ExtensionRateRow, utilization.get_extension_rate(conn, f))


@router.get(
    "/status/extension/summary",
    response_model=ExtensionSummary,
    summary="延長率の全体値 (2つの母集団)",
)
def extension_summary(f=Depends(get_filters), conn=Depends(get_db)):
    """全体の延長率。

    全契約ベース      8.25% (675 / 8,182)
    返却済+延長ベース 12.05% (675 / 5,603)

    数字が2つあるので、画面ではどちらの母集団かを必ず併記すること。
    """
    return ExtensionSummary(**utilization.get_extension_summary(conn, f))


@router.get(
    "/status/extension/category",
    response_model=list[ExtensionByCategoryRow],
    summary="契約期間 × カテゴリ の延長率",
)
def extension_by_category(f=Depends(get_filters), conn=Depends(get_db)):
    """ヒートマップ用。

    1契約が複数カテゴリを持つ場合は各カテゴリで数えるため、
    契約数を足すと全契約数を超える。カテゴリ内での比較に使うこと。
    """
    行一覧 = utilization.get_extension_by_category(conn, f)
    return モデルに詰め替える(ExtensionByCategoryRow, 行一覧)
