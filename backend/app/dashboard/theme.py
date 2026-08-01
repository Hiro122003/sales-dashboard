"""配色・フォント・共通レイアウト。

**すべてのグラフはこのファイルを経由する。** 各グラフで色やフォントを直書きしない。

色は notebook で使ったものをそのまま採用している。
notebook・レポート・画面で色が揃うため、資料と画面を並べたときに一貫性が出る。
"""

import plotly.graph_objects as go

# ---------------------------------------------------------------
# 基本の色
# ---------------------------------------------------------------

PRIMARY = "#4C78A8"  # 青。基本の系列色
ACCENT = "#E45756"  # 赤。強調・注目させたい系列
SUB = "#F58518"  # 橙。2番目の系列
GREEN = "#54A24B"  # 緑。3番目の系列
LIGHT = "#B7C4D8"  # 薄青。背景的な系列 (前年・比較対象など)
GRAY = "#6B7280"  # 補助テキスト
DARK = "#1F2A37"  # 本文テキスト

# 増減を表す色。ウォーターフォールで使う
UP = GREEN
DOWN = ACCENT

# ---------------------------------------------------------------
# 意味を持つ色は辞書で固定する
#
# **同じカテゴリがグラフによって違う色になってはいけない。**
# 各グラフで個別に色を指定せず、必ずここから引く。
# ---------------------------------------------------------------

CATEGORY_COLORS = {"家具": PRIMARY, "家電": SUB, "機材": GREEN}
CUSTOMER_COLORS = {"個人": PRIMARY, "法人": SUB}
STATUS_COLORS = {"返却済": LIGHT, "契約中": PRIMARY, "延長": ACCENT}
ABC_COLORS = {"A": ACCENT, "B": SUB, "C": LIGHT}
BASIS_COLORS = {"契約ベース": LIGHT, "按分ベース": ACCENT}

# 年度の色。前年を薄く、当年を濃くする
FISCAL_COLORS = {2024: LIGHT, 2025: PRIMARY}

# 連続値のカラースケール (ヒートマップ用)。薄青→青で theme の色に馴染ませる
HEATMAP_SCALE = [
    [0.0, "#FFFFFF"],
    [0.25, "#DCE4EF"],
    [0.5, "#B7C4D8"],
    [0.75, "#7C9AC0"],
    [1.0, PRIMARY],
]

# ---------------------------------------------------------------
# フォント
# ---------------------------------------------------------------

# 日本語が豆腐 (□) にならないよう Meiryo を直接指定する。
# japanize-matplotlib は使わない (更新停止・エラー実績あり)
JP_FONT = "Meiryo, sans-serif"


def apply_layout(fig, title=None, height=420, hovermode="x unified", showlegend=True):
    """全グラフ共通の見た目を当てる。

    **すべてのグラフはこの関数を通すこと。**
    個々のグラフで font や margin を指定しない (揃わなくなるため)。

    hovermode は既定で "x unified" (同じx位置の系列をまとめて出す)。
    ヒートマップや散布図など x が揃わない図では "closest" を渡す。

    ★タイトルと凡例の重なりについて★
    Plotlyはタイトルも横並びの凡例も「上の余白」の中に置く。
    余白が狭いと同じ場所に重なって、タイトルが凡例に隠れてしまう。
    そのため
        ・凡例を出す図は上の余白を広めに取る
        ・タイトルは図の一番上に固定する (yref="container")
        ・凡例はグラフ領域のすぐ上に置く (y=1.02)
    として、2つの居場所を分けている。
    余白は高さに対する割合ではなくピクセルで効くので、
    タイトルの位置は height から計算する。
    """
    # 凡例を出すときだけ上を広く取る。出さない図で広げると間延びするため
    if showlegend:
        上の余白 = 96
    else:
        上の余白 = 64

    # タイトルの上端を図の上から18pxの位置に置く。
    # yref="container" は図全体 (余白を含む) を 0〜1 とする座標系
    タイトルのy = 1 - (18 / height)

    fig.update_layout(
        template="plotly_white",
        font=dict(family=JP_FONT, size=13, color=DARK),
        title=dict(
            text=title,
            x=0.01,
            xanchor="left",
            y=タイトルのy,
            yanchor="top",
            yref="container",
            font=dict(size=18),
        ),
        margin=dict(l=60, r=30, t=上の余白, b=50),
        height=height,
        hovermode=hovermode,
        showlegend=showlegend,
        # グラフ領域のすぐ上。タイトルより下に来る
        legend=dict(orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom"),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    return fig


def empty_figure(message="該当するデータがありません"):
    """絞り込みの結果0件になったときに出す図。

    空の Figure をそのまま返すと軸だけの図になって不安を与えるので、
    理由を書いた文字を中央に置く。
    """
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper",
        yref="paper",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(family=JP_FONT, size=15, color=GRAY),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)

    return apply_layout(fig, showlegend=False)


# ---------------------------------------------------------------
# 数値の書式
# ---------------------------------------------------------------


def format_yen(金額):
    """金額を読みやすい単位にする。KPIカードなど狭い場所で使う。"""
    if 金額 is None:
        return "-"

    if abs(金額) >= 100_000_000:
        return f"{金額 / 100_000_000:,.2f}億円"
    if abs(金額) >= 10_000:
        return f"{金額 / 10_000:,.0f}万円"
    return f"{金額:,.0f}円"


def format_count(件数, 単位=""):
    if 件数 is None:
        return "-"
    return f"{件数:,}{単位}"


# ---------------------------------------------------------------
# 画面共通のスタイル (インラインCSS)
#
# Dash側はCSSファイルを持たずここに集約する。
# Next.js とは配色だけ共有し、見た目が完全に揃うことは求めない。
# ---------------------------------------------------------------

PAGE_STYLE = {
    "fontFamily": JP_FONT,
    "backgroundColor": "#F7F8FA",
    "minHeight": "100vh",
    "padding": "0 0 40px 0",
    "color": DARK,
}

CARD_STYLE = {
    "backgroundColor": "white",
    "borderRadius": "8px",
    "padding": "16px 20px",
    "boxShadow": "0 1px 3px rgba(0,0,0,0.08)",
    "border": "1px solid #E5E7EB",
}

CONTENT_STYLE = {
    "maxWidth": "1400px",
    "margin": "0 auto",
    "padding": "0 20px",
}
