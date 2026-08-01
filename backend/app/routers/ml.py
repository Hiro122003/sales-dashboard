"""併売分析 (アソシエーション分析) のエンドポイント。

**顧客区分でフィルタできるようにしてある。**
機材は法人のみ、個人は家具・家電のみという構造があるため、
全体で分析すると法人だけの現象が埋もれる。

延長予測のエンドポイントは無い。03で検証した結果 ROC-AUC 約0.5 で
予測不能と判明したため実装していない。
"""

from fastapi import APIRouter, Depends, Query

from ..db import get_db
from ..schemas import AssociationRule, BasketSummary, CooccurrenceMatrix
from ..services import ml as ml_service
from .deps import モデルに詰め替える

router = APIRouter(prefix="/api/ml", tags=["ml"])

# 顧客区分の説明。3つのエンドポイントで同じものを使う
顧客区分の説明 = "個人 / 法人。省略すると全体。機材は法人のみなので区分で結果が大きく変わる"


@router.get("/basket/summary", response_model=BasketSummary, summary="バスケットの概要")
def basket_summary(
    customer_type: str | None = Query(None, description=顧客区分の説明),
    conn=Depends(get_db),
):
    """契約数・扱う商品数・1契約あたりの平均商品数。

    バスケットの単位は契約。同じ商品を複数借りても1回として数える
    (「一緒に借りられたか」を見る手法のため)。
    """
    return BasketSummary(**ml_service.get_basket_summary(conn, customer_type))


@router.get("/basket/matrix", response_model=CooccurrenceMatrix, summary="商品の共起行列")
def basket_matrix(
    customer_type: str | None = Query(None, description=顧客区分の説明),
    conn=Depends(get_db),
):
    """同じ契約で一緒に借りられた回数の行列。

    並び順は単体の出現回数が多い順。対角成分は0にしてある。
    """
    return CooccurrenceMatrix(**ml_service.get_cooccurrence(conn, customer_type))


@router.get("/basket/rules", response_model=list[AssociationRule], summary="アソシエーションルール")
def basket_rules(
    customer_type: str | None = Query(None, description=顧客区分の説明),
    min_support: float = Query(
        ml_service.DEFAULT_MIN_SUPPORT, ge=0.001, le=1.0,
        description="その組み合わせが出る契約の割合の下限",
    ),
    min_lift: float = Query(
        ml_service.DEFAULT_MIN_LIFT, ge=0.0, le=100.0,
        description="リフトの下限。1.0以下は「一緒に借りられやすいとは言えない」",
    ),
    conn=Depends(get_db),
):
    """リフトの高い順に返す。

    既定値 (min_support=0.02 / min_lift=1.0) でのルール数:
    全体 2,764件 / 個人 1,374件 / 法人 4,914件。
    """
    ルール = ml_service.get_rules(conn, customer_type, min_support, min_lift)
    return モデルに詰め替える(AssociationRule, ルール)
