"""画面1 (売上サマリー) のコールバック。

**集計はしない。** services/revenue.py を呼び、DataFrame にしてから figures に渡す。
services は list[dict] を返すので、ここで DataFrame に変換する
(figures は DataFrame だけを受け取る約束のため)。
"""

import pandas as pd
from dash import Input, Output, callback

from ...db import get_connection
from ...filters import Filters
from ...services import revenue as revenue_service
from .. import theme
from ..components.kpi import render_card, render_card_row
from ..figures import revenue as revenue_figures


def _条件に変換する(ストアの中身):
    """filter-store の辞書を Filters に直す。

    basis は絞り込み条件ではなく表示の選択なので Filters には入れない。
    """
    return Filters.from_dict(ストアの中身 or {})


def _基準を取る(ストアの中身):
    if not ストアの中身:
        return "contract"
    return ストアの中身.get("basis") or "contract"


@callback(
    Output("kpi-cards", "children"),
    Input("filter-store", "data"),
)
def KPIカードを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        指標 = revenue_service.get_kpi(conn, 条件)
        年度別 = revenue_service.get_fiscal_summary(conn, 条件)
    finally:
        conn.close()

    # --- 前年比。年度が2つ揃っているときだけ出す ---
    前年比の文字 = "前年度のデータなし"
    前年比の色 = None
    if len(年度別) == 2:
        前年度 = 年度別[0]["revenue"]
        当年度 = 年度別[1]["revenue"]
        if 前年度 > 0:
            増減率 = (当年度 - 前年度) / 前年度 * 100
            前年比の文字 = f"{増減率:+.1f}%"
            前年比の色 = theme.GREEN if 増減率 >= 0 else theme.ACCENT

    # --- 配送料を含むかどうかで注記を変える ---
    if 指標["配送料を含む"]:
        売上の注記 = f"明細計 {theme.format_yen(指標['明細計'])} + 配送料 {theme.format_yen(指標['配送料'])}"
    else:
        売上の注記 = "カテゴリ絞り込み中のため配送料を含みません"

    # --- 継続収益比率は「どの期間で割ったか」を必ず添える ---
    期間 = 指標["比率の対象期間"]
    if 期間.get("開始") or 期間.get("終了"):
        比率の注記 = f"対象: {期間.get('開始')} 〜 {期間.get('終了')} に計上される分"
    else:
        比率の注記 = "対象: 契約期間の全体 (未来の計上分を含む)"

    カード一覧 = [
        render_card(
            "総売上",
            theme.format_yen(指標["総売上"]),
            補足=None,
            注記=売上の注記,
        ),
        render_card(
            "契約数",
            theme.format_count(指標["契約数"], "件"),
            補足=f"顧客 {指標['顧客数']:,}社・人 / 明細 {指標['明細数']:,}件",
        ),
        render_card(
            "平均契約額",
            theme.format_yen(指標["平均契約額"]),
            補足="1契約あたり",
        ),
        render_card(
            "前年度比 (売上)",
            前年比の文字,
            補足="FY2024 → FY2025",
            強調色=前年比の色,
        ),
        render_card(
            "継続収益の比率",
            f"{指標['継続収益比率']:.1f}%",
            補足=f"初期費用 {指標['初期費用比率']:.1f}% ({theme.format_yen(指標['初期費用'])})",
            注記=比率の注記,
        ),
    ]

    return render_card_row(カード一覧)


@callback(
    Output("graph-monthly-revenue", "figure"),
    Output("monthly-revenue-note", "children"),
    Input("filter-store", "data"),
)
def 月次売上を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)
    基準 = _基準を取る(ストアの中身)
    もう一方の基準 = "accrual" if 基準 == "contract" else "contract"

    conn = get_connection()
    try:
        主の行 = revenue_service.get_monthly_revenue(conn, 条件, basis=基準)
        副の行 = revenue_service.get_monthly_revenue(conn, 条件, basis=もう一方の基準)
    finally:
        conn.close()

    df主 = pd.DataFrame(主の行)
    df副 = pd.DataFrame(副の行)

    fig = revenue_figures.月次売上(df主, df副, 基準)

    # 契約ベースと按分ベースで合計が違って見える理由を説明する。
    # 期間で切ると按分は範囲外にずれ込む分が落ちるため
    主の合計 = df主["revenue"].sum() if not df主.empty else 0
    副の合計 = df副["revenue"].sum() if not df副.empty else 0

    注記 = (
        f"表示範囲の合計 — "
        f"{revenue_figures.BASIS_LABELS[基準]}: {theme.format_yen(主の合計)} / "
        f"{revenue_figures.BASIS_LABELS[もう一方の基準]}: {theme.format_yen(副の合計)}。"
        "　按分ベースは契約期間の各月に配分するため、期間で絞ると範囲外にずれ込む分が落ちます。"
    )

    return fig, 注記


@callback(
    Output("graph-revenue-breakdown", "figure"),
    Input("filter-store", "data"),
)
def 認識売上の内訳を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = revenue_service.get_revenue_breakdown(conn, 条件)
    finally:
        conn.close()

    return revenue_figures.認識売上の内訳(pd.DataFrame(行一覧))


@callback(
    Output("graph-fiscal-monthly", "figure"),
    Input("filter-store", "data"),
)
def 年度別の月次推移を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = revenue_service.get_fiscal_monthly(conn, 条件)
    finally:
        conn.close()

    return revenue_figures.年度別の月次推移(pd.DataFrame(行一覧))


@callback(
    Output("graph-fiscal-heatmap", "figure"),
    Input("filter-store", "data"),
)
def ヒートマップを更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        行一覧 = revenue_service.get_fiscal_monthly(conn, 条件)
    finally:
        conn.close()

    return revenue_figures.年度と月のヒートマップ(pd.DataFrame(行一覧))


@callback(
    Output("graph-fiscal-waterfall", "figure"),
    Input("filter-store", "data"),
)
def 増減分解を更新する(ストアの中身):
    条件 = _条件に変換する(ストアの中身)

    conn = get_connection()
    try:
        内訳 = revenue_service.get_fiscal_waterfall(conn, 条件)
        年度別 = revenue_service.get_fiscal_summary(conn, 条件)
    finally:
        conn.close()

    # ウォーターフォールの始点と終点になる年度合計を取り出す
    年度ごとの売上 = {}
    for 行 in 年度別:
        年度ごとの売上[行["fiscal_year"]] = 行["revenue"]

    fy2024 = 年度ごとの売上.get(2024, 0)
    fy2025 = 年度ごとの売上.get(2025, 0)

    return revenue_figures.年度の増減分解(pd.DataFrame(内訳), fy2024, fy2025)
