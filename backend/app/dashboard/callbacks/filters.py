"""フィルタバーと filter-store の同期、ヘッダーの表示。

流れ:
    フィルタ部品を操作 → filter-store を更新 → 各グラフのコールバックが動く
    クリアボタン       → フィルタ部品を初期値に戻す → 上の流れに乗る

filter-store は storage_type="session" なので、画面を移動しても
リロードしても条件が残る。
"""

from dash import Input, Output, callback, html

from ...db import get_connection
from ...services import meta
from ..components.filter_bar import (
    ID_BASIS,
    ID_CATEGORY,
    ID_CUSTOMER_TYPE,
    ID_PERIOD,
    ID_REGION,
    ID_RENTAL_MONTHS,
    月の一覧を作る,
)
from ..components.header import build_nav, render_filter_chip


@callback(
    Output("nav-links", "children"),
    Input("url", "pathname"),
)
def ナビの選択状態を更新する(現在のURL):
    """今いる画面のリンクを強調する。

    ヘッダーはアプリ全体で1つしか作らないので、
    選択状態だけをここで差し替える。
    URLには /dash が付いてくるので、比べる前に外す。
    """
    パス = 現在のURL or "/"

    接頭辞 = "/dash"
    if パス.startswith(接頭辞):
        パス = パス[len(接頭辞):]

    if パス in ("", "/"):
        パス = "/revenue"

    return build_nav(パス)


def _選択肢を読む():
    """フィルタの選択肢をDBから取る。接続は都度開いて閉じる。"""
    conn = get_connection()
    try:
        return meta.get_filter_options(conn)
    finally:
        conn.close()


@callback(
    Output("filter-store", "data"),
    Input(ID_PERIOD, "value"),
    Input(ID_BASIS, "value"),
    Input(ID_CUSTOMER_TYPE, "value"),
    Input(ID_CATEGORY, "value"),
    Input(ID_REGION, "value"),
    Input(ID_RENTAL_MONTHS, "value"),
)
def フィルタをストアに書く(期間, 基準, 顧客区分, カテゴリ, 地域, 契約期間):
    """フィルタ部品の状態を filter-store にまとめる。

    期間スライダーは「何番目の月か」を返すので、"YYYY-MM" に直してから入れる。
    """
    選択肢 = _選択肢を読む()
    月一覧 = 月の一覧を作る(選択肢["date_min"], 選択肢["date_max"])

    開始の月 = 月一覧[期間[0]]
    終了の月 = 月一覧[期間[1]]

    # 空リストは「絞り込みなし」。None を入れないよう or [] で揃える
    return {
        "date_from": 開始の月,
        "date_to": 終了の月,
        "basis": 基準,
        "customer_type": 顧客区分 or [],
        "category": カテゴリ or [],
        "region": 地域 or [],
        "rental_months": 契約期間 or [],
    }


@callback(
    Output(ID_PERIOD, "value"),
    Output(ID_BASIS, "value"),
    Output(ID_CUSTOMER_TYPE, "value"),
    Output(ID_CATEGORY, "value"),
    Output(ID_REGION, "value"),
    Output(ID_RENTAL_MONTHS, "value"),
    Input("clear-filters", "n_clicks"),
    prevent_initial_call=True,
)
def フィルタをクリアする(クリック数):
    """すべてのフィルタを初期値に戻す。

    部品の値を戻すと、上のコールバックが動いて filter-store も戻る。
    """
    選択肢 = _選択肢を読む()
    月一覧 = 月の一覧を作る(選択肢["date_min"], 選択肢["date_max"])

    return [0, len(月一覧) - 1], "contract", [], [], [], []


@callback(
    Output("filter-summary", "children"),
    Input("filter-store", "data"),
)
def 絞り込みサマリーを出す(条件):
    """今どの条件で見ているかをヘッダーに出す。

    フィルタを全画面で共有しているため、これが無いと
    「なぜこの数字なのか」が分からなくなる。
    """
    if not 条件:
        return [render_filter_chip("全データ")]

    選択肢 = _選択肢を読む()

    タグ一覧 = []

    # 期間。全期間ならわざわざ出さない
    全期間である = (
        条件.get("date_from") == 選択肢["date_min"]
        and 条件.get("date_to") == 選択肢["date_max"]
    )
    if not 全期間である:
        タグ一覧.append(render_filter_chip(f"{条件.get('date_from')} 〜 {条件.get('date_to')}"))

    # 売上基準は常に出す。どちらで見ているかで数字が変わるため
    基準の表示 = "契約ベース" if 条件.get("basis") == "contract" else "按分ベース"
    タグ一覧.append(render_filter_chip(基準の表示))

    for キー in ["customer_type", "category", "region"]:
        値一覧 = 条件.get(キー) or []
        if 値一覧:
            タグ一覧.append(render_filter_chip(" / ".join(値一覧)))

    契約期間 = 条件.get("rental_months") or []
    if 契約期間:
        月の文字列 = []
        for 月数 in 契約期間:
            月の文字列.append(f"{月数}ヶ月")
        タグ一覧.append(render_filter_chip(" / ".join(月の文字列)))

    # 基準タグしか無い = 実質的に絞り込んでいない
    if len(タグ一覧) == 1 and 全期間である:
        タグ一覧.insert(0, render_filter_chip("全データ"))

    # カテゴリを選んでいるときは配送料が外れることを添える
    if 条件.get("category"):
        タグ一覧.append(
            html.Span(
                "配送料を除く",
                style={
                    "fontSize": "12px",
                    "padding": "3px 10px",
                    "borderRadius": "12px",
                    "backgroundColor": "#FDEDED",
                    "color": "#B42318",
                    "border": "1px solid #F5C6C4",
                },
            )
        )

    return タグ一覧


@callback(
    Output("last-updated", "children"),
    Input("filter-store", "data"),
)
def 最終更新を出す(_条件):
    """データ最終更新日時。filter-store を入力にしているのは
    ページを開いたときに1度動かすため (値そのものは使わない)。
    """
    conn = get_connection()
    try:
        結果 = meta.get_last_updated(conn)
    finally:
        conn.close()

    if 結果 is None:
        return "データ最終更新: 不明"

    return f"データ最終更新: {結果['uploaded_at']}"
