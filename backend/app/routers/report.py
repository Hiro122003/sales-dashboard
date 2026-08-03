"""PowerPointレポートのダウンロード。

キャッシュ (data/cache/report.pptx) があればそれを返すだけなので待ち時間ゼロ。
無ければその場で生成する (数秒)。
アップロードで新しいデータを取り込むとキャッシュは捨てられる。
"""

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from ..db import get_db
from ..services import report as report_service

router = APIRouter(prefix="/api/report", tags=["report"])

# PowerPoint の MIME タイプ
PPTX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _日本語ファイル名のヘッダ(ファイル名):
    """Content-Disposition を組み立てる。

    ★日本語のファイル名をそのまま書くとブラウザが解釈できない★
    RFC 5987 の filename*=UTF-8''<percent-encoded> 形式で指定する。
    古いブラウザ向けに ASCII の filename= も併記しておく。
    """
    パーセントエンコード = quote(ファイル名)

    return {
        "Content-Disposition": (
            f'attachment; filename="report.pptx"; '
            f"filename*=UTF-8''{パーセントエンコード}"
        )
    }


@router.get(
    "/pptx",
    summary="レポートをPowerPointでダウンロード",
    response_class=Response,
    responses={
        200: {
            "content": {PPTX_MEDIA_TYPE: {}},
            "description": "PowerPointファイル (20スライド)",
        }
    },
)
def download_pptx(
    refresh: bool = Query(False, description="キャッシュを無視して作り直す"),
    conn=Depends(get_db),
):
    """全データの定型レポートを返す。**画面の絞り込み条件は反映しない。**

    フィルタごとに作ると毎回生成の待ち時間が出るため、常に同じ内容の配布用資料とする。

    生成の最初に検算を行い、**数字が壊れていたらレポートを作らずに500を返す**。
    それらしい数字の資料が出回るのを防ぐため。

    PDFが必要な場合は、PowerPointで開いて「名前を付けて保存」→「PDF」で出力してください
    (アプリ側にPDF生成は実装していません)。
    """
    try:
        中身 = report_service.get_report_bytes(conn, use_cache=not refresh)
    except report_service.レポート生成中止 as エラー:
        raise HTTPException(status_code=500, detail=str(エラー))

    # ★StreamingResponse を使わないこと★
    #
    # BytesIO を StreamingResponse に渡すと、中身を**行単位**で反復する。
    # pptx はZIPなので改行コードが大量に含まれ、細切れのチャンクが
    # 何千個も生成されて配信が数秒かかる (コンテナ越しだとさらに遅い)。
    #
    # メモリ上に全部ある以上、Response で一度に返すのが正しい。
    # Content-Length も付くのでブラウザが進捗を出せる。
    return Response(
        content=中身,
        media_type=PPTX_MEDIA_TYPE,
        headers=_日本語ファイル名のヘッダ(report_service.REPORT_FILENAME),
    )
