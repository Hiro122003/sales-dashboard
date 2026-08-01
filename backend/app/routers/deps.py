"""全エンドポイントで共通のクエリパラメータ。

絞り込み条件の受け取り方をここ1か所に決める。
各ルーターは Depends(get_filters) を書くだけでよい。

指定の形は2通りとも受け付ける。
    ?category=家具&category=家電   (繰り返す形。OpenAPI の標準)
    ?category=家具,家電            (カンマ区切り。URLが短くて手で叩きやすい)
"""

from fastapi import HTTPException, Query

from ..filters import Filters
from ..schemas import AppliedFilters


def カンマ区切りも展開する(値一覧):
    """クエリの値をリストに整える。

    未指定 (None) と空リストはどちらも「絞り込みなし」として空リストを返す。
    None と空リストを混在させない約束 (filters.py) をここで守る。
    """
    if not 値一覧:
        return []

    結果 = []
    for 値 in 値一覧:
        for 部分 in str(値).split(","):
            整えた値 = 部分.strip()
            if 整えた値:
                結果.append(整えた値)
    return 結果


def get_filters(
    date_from: str | None = Query(
        None,
        description="期間の開始 (YYYY-MM)。契約ベースでは契約日、按分ベースでは計上月に当たる",
        examples=["2024-04"],
    ),
    date_to: str | None = Query(
        None, description="期間の終了 (YYYY-MM)", examples=["2026-03"]
    ),
    customer_type: list[str] | None = Query(
        None, description="個人 / 法人。未指定なら全件", examples=[["法人"]]
    ),
    category: list[str] | None = Query(
        None,
        description=(
            "家具 / 家電 / 機材。未指定なら全件。"
            "★指定すると売上から配送料が外れる★ "
            "配送料は契約単位の費目で商品に紐づかないため。"
            "その場合 shipping_included が false になる"
        ),
        examples=[["機材"]],
    ),
    region: list[str] | None = Query(None, description="都道府県。未指定なら全件"),
    rental_months: list[str] | None = Query(
        None, description="契約期間(月)。1 / 3 / 6 / 12 / 24 / 36", examples=[["12", "24"]]
    ),
):
    """クエリパラメータを Filters に変換する。"""
    契約期間の文字列 = カンマ区切りも展開する(rental_months)

    契約期間 = []
    for 値 in 契約期間の文字列:
        try:
            契約期間.append(int(値))
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail=f"rental_months には数値を指定してください: {値}",
            )

    return Filters(
        date_from=date_from,
        date_to=date_to,
        customer_type=カンマ区切りも展開する(customer_type),
        category=カンマ区切りも展開する(category),
        region=カンマ区切りも展開する(region),
        rental_months=契約期間,
    )


def モデルに詰め替える(モデル, 行一覧):
    """辞書のリストを Pydantic モデルのリストにする。

    services が日本語キーで返す辞書も、モデル側の alias で受けられるので
    そのまま渡してよい。
    """
    結果 = []
    for 行 in 行一覧:
        結果.append(モデル.model_validate(行))
    return 結果


def applied_filters(f):
    """今どの条件で集計したかを返す。画面のヘッダー表示に使う。"""
    return AppliedFilters(
        date_from=f.date_from,
        date_to=f.date_to,
        customer_type=f.customer_type,
        category=f.category,
        region=f.region,
        rental_months=f.rental_months,
        shipping_included=f.is_shipping_included(),
    )
