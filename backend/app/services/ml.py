"""併売分析 (アソシエーション分析)。notebooks/03_ml.ipynb で検証済みの内容を移植。

**バスケットの単位は契約。** 1つの契約に含まれる商品の集合を1回の買い物とみなす。

★同じ商品を複数借りても1回として数える★
バスケットは「その商品を含む/含まない」の True/False にしかならないので、
数量は考慮しない。「何個借りたか」ではなく「一緒に借りられたか」を見る手法のため、
これで正しい。

★顧客区分でフィルタできるようにすること★
機材は法人のみ、個人は家具・家電のみという構造があるため、
全体で分析すると法人だけの現象が埋もれる。
    個人: 5,308契約 / 12商品 / 1,374ルール
    法人: 2,874契約 / 17商品 / 4,914ルール

計算が軽いので事前計算はしない。リクエストごとに実行してよい。

--- 実装しないもの ---
**延長予測 (二値分類) は実装しない。** 03で検証した結果、ROC-AUC 約0.5 で
予測不能と判明した。ダミーデータの延長ステータスがほぼランダムに割り当てられている
ことが原因で、モデルやハイパーパラメータの問題ではない。
効かないモデルを画面に出すと「それらしい数字が出ているだけ」の誤解を生む。
"""

import numpy as np
import pandas as pd
from mlxtend.frequent_patterns import apriori, association_rules

# スライダーの既定値 (notebook 03 と同じ)
DEFAULT_MIN_SUPPORT = 0.02
DEFAULT_MIN_LIFT = 1.0


def _契約と商品を取る(conn, customer_type=None):
    """契約IDと商品名の組を取る。

    DISTINCT を付けて「同じ契約に同じ商品が複数明細ある」場合を1つにまとめる。
    バスケットは含む/含まないだけを見るため。
    """
    条件 = ""
    パラメータ = []

    if customer_type:
        条件 = "WHERE c.customer_type = ?"
        パラメータ.append(customer_type)

    sql = f"""
        SELECT DISTINCT c.contract_id, i.product_name
        FROM contract_items i
        JOIN contracts c ON c.contract_id = i.contract_id
        {条件}
    """
    行一覧 = []
    for 行 in conn.execute(sql, パラメータ).fetchall():
        行一覧.append({"contract_id": 行["contract_id"], "product_name": 行["product_name"]})

    return pd.DataFrame(行一覧)


def build_basket_table(conn, customer_type=None):
    """契約 × 商品 の True/False 表を作る。

    1行 = 1契約、1列 = 1商品。値は「その契約にその商品が含まれるか」。

    notebook では mlxtend の TransactionEncoder を使ったが、
    SQLで DISTINCT を取っていれば crosstab で同じ表が作れる。
    依存を1つ減らし、何をしているかも読みやすいのでこちらにした。
    """
    組み合わせ = _契約と商品を取る(conn, customer_type)

    if 組み合わせ.empty:
        return pd.DataFrame()

    件数の表 = pd.crosstab(組み合わせ["contract_id"], 組み合わせ["product_name"])

    # 0/1 を True/False にする。apriori は真偽値の表を受け取る
    return 件数の表 > 0


def get_basket_summary(conn, customer_type=None):
    """バスケットの概要。画面の説明文に出す。"""
    表 = build_basket_table(conn, customer_type)

    if 表.empty:
        return {"contract_count": 0, "product_count": 0, "avg_products": 0}

    # 1契約あたりの商品数の平均
    契約ごとの商品数 = 表.sum(axis=1)

    return {
        "contract_count": len(表),
        "product_count": len(表.columns),
        "avg_products": float(契約ごとの商品数.mean()),
    }


def get_cooccurrence(conn, customer_type=None):
    """商品の共起行列。同じ契約で一緒に借りられた回数。

    行列の対角成分はその商品単体の出現回数になる。
    それが一番大きくて他が見えなくなるので、0にしてから返す。

    並び順は単体の出現回数が多い順。よく出る商品が左上に来る。
    """
    表 = build_basket_table(conn, customer_type)

    if 表.empty:
        return {"products": [], "matrix": []}

    数値表 = 表.astype(int)

    # 転置して掛けると「商品i と 商品j が同じ契約に出た回数」の行列になる
    共起 = 数値表.T.dot(数値表)

    # 対角 = 単体の出現回数。並べ替えに使うので先に取っておく
    単体の出現回数 = pd.Series(np.diag(共起), index=共起.index)

    # pandas 3.0 では .values が読み取り専用になるため、コピーしてから書き換える
    共起の値 = 共起.to_numpy(copy=True)
    np.fill_diagonal(共起の値, 0)
    共起 = pd.DataFrame(共起の値, index=共起.index, columns=共起.columns)

    並び順 = 単体の出現回数.sort_values(ascending=False).index
    共起 = 共起.loc[並び順, 並び順]

    return {
        "products": list(共起.index),
        "matrix": 共起.to_numpy().tolist(),
        "single_counts": [int(単体の出現回数[商品]) for 商品 in 共起.index],
    }


def get_rules(conn, customer_type=None, min_support=DEFAULT_MIN_SUPPORT,
              min_lift=DEFAULT_MIN_LIFT):
    """アソシエーションルールを抽出する。

    support    … その組み合わせが全契約のうち何割で出るか
    confidence … 条件の商品を借りた契約のうち、結果の商品も借りた割合
    lift       … 偶然より何倍出やすいか。1.0より大きいほど関係が強い

    lift が1.0以下のものは「一緒に借りられやすいとは言えない」ので既定で落とす。
    """
    表 = build_basket_table(conn, customer_type)

    if 表.empty:
        return []

    # よく出る商品の組み合わせを見つける
    頻出の組み合わせ = apriori(表, min_support=min_support, use_colnames=True)

    if 頻出の組み合わせ.empty:
        return []

    # mlxtend のバージョンによって引数が違う。両方に対応する
    try:
        ルール = association_rules(頻出の組み合わせ, metric="lift", min_threshold=min_lift)
    except TypeError:
        ルール = association_rules(
            頻出の組み合わせ, num_itemsets=len(表), metric="lift", min_threshold=min_lift
        )

    if ルール.empty:
        return []

    ルール = ルール.sort_values("lift", ascending=False).reset_index(drop=True)

    # frozenset のままだと読めないので文字列にする
    結果 = []
    for _, 行 in ルール.iterrows():
        条件の商品 = sorted(行["antecedents"])
        結果の商品 = sorted(行["consequents"])

        結果.append(
            {
                "antecedents": ", ".join(条件の商品),
                "consequents": ", ".join(結果の商品),
                "antecedent_items": 条件の商品,
                "consequent_items": 結果の商品,
                "support": float(行["support"]),
                "confidence": float(行["confidence"]),
                "lift": float(行["lift"]),
            }
        )

    return 結果


def get_rule_scatter(conn, customer_type=None, min_support=DEFAULT_MIN_SUPPORT,
                     min_lift=DEFAULT_MIN_LIFT):
    """ルールの分布 (support × confidence、点の大きさ = lift) 用のデータ。

    顧客区分を指定しない場合は、全体・個人・法人を分けて返す。
    区分によってルールの散らばり方が違うことを1枚で見せるため。
    """
    if customer_type:
        区分一覧 = [customer_type]
    else:
        区分一覧 = ["個人", "法人"]

    まとめ = []
    for 区分 in 区分一覧:
        ルール = get_rules(conn, 区分, min_support, min_lift)
        for ルール1件 in ルール:
            ルール1件["customer_type"] = 区分
            まとめ.append(ルール1件)

    return まとめ
