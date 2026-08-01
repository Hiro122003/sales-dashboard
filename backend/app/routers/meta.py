"""稼働確認・フィルタの選択肢・データ最終更新日時。"""

from fastapi import APIRouter, Depends, HTTPException

from ..db import get_db
from ..schemas import FilterOptions, HealthResponse, LastUpdated
from ..services import meta

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health", response_model=HealthResponse, summary="稼働確認")
def health(conn=Depends(get_db)):
    """APIとDBが動いているかを返す。契約数も返すので中身の有無も分かる。"""
    件数 = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]

    return HealthResponse(status="ok", database="connected", contract_count=件数)


@router.get("/filters", response_model=FilterOptions, summary="フィルタの選択肢")
def filter_options(conn=Depends(get_db)):
    """フィルタに出す選択肢の一覧。

    値はDBの中身から作るので、データを差し替えれば選択肢も追従する。
    date_max (契約日の上限) と accrual_month_max (按分の上限) は別物である点に注意。
    """
    return FilterOptions(**meta.get_filter_options(conn))


@router.get("/last-updated", response_model=LastUpdated, summary="データ最終更新日時")
def last_updated(conn=Depends(get_db)):
    """最後に取り込みが成功した日時。全画面のヘッダーに出す。"""
    結果 = meta.get_last_updated(conn)

    if 結果 is None:
        raise HTTPException(status_code=404, detail="取り込み履歴がありません")

    return LastUpdated(**結果)
