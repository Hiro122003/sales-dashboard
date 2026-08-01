"""データアップロードのエンドポイント。

★必ず2段階★

    POST /api/upload/validate  検証だけ。DBには一切触らない
    POST /api/upload/commit    一時的に投入 → 検証 → 確定

**検証せずに取り込むエンドポイントを作らないこと。**
ユーザーが検証レポートを見て確認してから取り込む流れを崩さない。
"""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from .. import config
from ..db import get_db
from ..schemas import UploadHistoryRow, UploadResult, UploadValidation
from ..services import meta
from ..services import upload as upload_service
from .deps import モデルに詰め替える

router = APIRouter(prefix="/api/upload", tags=["upload"])


async def _中身を読む(アップロードファイル):
    """アップロードされたファイルの中身を読む。

    上限を超えていたら途中で止める。全部メモリに載せてから測ると、
    巨大なファイルを送られたときにそこで落ちてしまうため。
    """
    上限 = config.UPLOAD_MAX_BYTES
    かたまりの大きさ = 1024 * 1024  # 1MBずつ読む

    中身 = bytearray()
    while True:
        かたまり = await アップロードファイル.read(かたまりの大きさ)
        if not かたまり:
            break

        中身.extend(かたまり)

        if len(中身) > 上限:
            上限のMB = 上限 / 1024 / 1024
            raise HTTPException(
                status_code=413,
                detail=f"ファイルが大きすぎます (上限 {上限のMB:.0f}MB)",
            )

    return bytes(中身)


@router.post(
    "/validate",
    response_model=UploadValidation,
    summary="アップロードするExcelを検証する (DBは変更しない)",
)
async def validate(file: UploadFile = File(..., description=".xlsx ファイル")):
    """検証だけを行い、レポートを返す。**DBには一切触らない。**

    検証の内容は notebooks/01 で行った検算そのもの。

    | # | 検証 | 失敗時 |
    |---|---|---|
    | 1 | 拡張子 .xlsx / サイズ20MB以内 | 拒否 |
    | 2 | 必要な2シートが存在する | 拒否 |
    | 3 | 必須列17個がすべて存在する | 拒否 |
    | 4 | 日付・数値が変換できる | 拒否 |
    | 5 | 明細計の式が合う | 警告 |
    | 6 | 契約金額合計が合う | 警告 |
    | 7 | 按分の合計が総売上と一致する | 警告 |
    | 8 | 商品マスタに無い商品がない | 警告 |

    構造の問題 (1〜4) は `ok: false` になり取り込めません。
    内容の問題 (5〜8) は `warnings` に入りますが、取り込むかはユーザーが決めます
    (新しいデータで料金体系が変わることがあるため)。

    `.xlsm` (マクロ付き) は受け付けません。
    """
    中身 = await _中身を読む(file)

    return UploadValidation.model_validate(upload_service.validate(中身, file.filename))


@router.post("/commit", response_model=UploadResult, summary="検証してから取り込む")
async def commit(file: UploadFile = File(..., description=".xlsx ファイル")):
    """検証を通してからDBを全置換する。

    取り込み前に `data/backup/rental_YYYYMMDD_HHMMSS.db` へ退避します。

    書き込みはトランザクションの中で行い、**確定する前にDBから数字を読み直して検算**します。
    合わなければロールバックするので、失敗しても既存のデータは残ります。
    成功・失敗のどちらも `upload_history` に記録されます。

    検証で拒否された場合は `success: false` を返し、DBには触れません。
    """
    中身 = await _中身を読む(file)

    結果 = upload_service.commit(中身, file.filename)

    return UploadResult.model_validate(結果)


@router.get("/history", response_model=list[UploadHistoryRow], summary="取り込み履歴")
def history(
    limit: int = Query(20, ge=1, le=200, description="返す件数"),
    conn=Depends(get_db),
):
    """取り込みの履歴。新しい順。失敗した取り込みも残ります。"""
    return モデルに詰め替える(UploadHistoryRow, meta.get_upload_history(conn, limit=limit))
