"""画面3 (顧客分析) のグラフ。

顧客の売上は契約単位なので Σ明細計 + 配送料。
ただしカテゴリで絞り込んでいるときは配送料が外れる (filters.py の約束2)。
"""

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .. import theme


def _顧客区分の色を並べる(区分一覧):
    色一覧 = []
    for 区分 in 区分一覧:
        色一覧.append(theme.CUSTOMER_COLORS.get(区分, theme.GRAY))
    return 色一覧


def 顧客区分別の3指標(df):
    """顧客区分別の売上・顧客数・LTV を3枚並べる。

    1枚に混ぜると単位が違って比べられないので、横に3つ並べる。
    LTV は「1顧客あたりの累計売上」。データ期間が2年なのでその2年間の累計であり、
    生涯価値の推定ではない。
    """
    if df.empty:
        return theme.empty_figure()

    fig = make_subplots(
        rows=1,
        cols=3,
        subplot_titles=("売上", "顧客数", "LTV (1顧客あたり売上)"),
        horizontal_spacing=0.10,
    )

    色 = _顧客区分の色を並べる(df["customer_type"])

    fig.add_bar(
        x=df["customer_type"],
        y=df["revenue"],
        marker_color=色,
        showlegend=False,
        hovertemplate="%{x}<br>売上 %{y:,.0f}円<extra></extra>",
        row=1,
        col=1,
    )
    fig.add_bar(
        x=df["customer_type"],
        y=df["customer_count"],
        marker_color=色,
        showlegend=False,
        hovertemplate="%{x}<br>顧客数 %{y:,}<extra></extra>",
        row=1,
        col=2,
    )
    fig.add_bar(
        x=df["customer_type"],
        y=df["ltv"],
        marker_color=色,
        showlegend=False,
        hovertemplate="%{x}<br>LTV %{y:,.0f}円<extra></extra>",
        row=1,
        col=3,
    )

    # サブプロットの見出しにも共通フォントを当てる
    for 注釈 in fig.layout.annotations:
        注釈.font = dict(family=theme.JP_FONT, size=13, color=theme.DARK)

    return theme.apply_layout(
        fig,
        title="顧客区分別 売上・顧客数・LTV",
        hovermode="closest",
        showlegend=False,
    )


def 売上集中度カーブ(df):
    """上位何%の顧客で売上の何%を占めるか。

    完全に均等なら対角線に重なる。実際は上位10顧客 (3.1%) で69.9%と極端に偏る。
    対角線を引いて「どれだけ偏っているか」を目で見られるようにする。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    # 完全に均等だった場合の線
    fig.add_scatter(
        x=[0, 100],
        y=[0, 100],
        name="完全に均等な場合",
        mode="lines",
        line=dict(color=theme.GRAY, width=1, dash="dash"),
        hoverinfo="skip",
    )

    fig.add_scatter(
        x=df["customer_share"],
        y=df["revenue_share"],
        name="実際の集中度",
        mode="lines",
        line=dict(color=theme.ACCENT, width=2.5),
        fill="tozeroy",
        fillcolor="rgba(228, 87, 86, 0.10)",
        customdata=df["customer_name"],
        hovertemplate=(
            "上位 %{x:.1f}% の顧客<br>売上の %{y:.1f}%"
            "<br>(この位置: %{customdata})<extra></extra>"
        ),
    )

    fig.update_layout(
        xaxis=dict(title="顧客の割合 (上位から, %)", range=[0, 100]),
        yaxis=dict(title="売上の累積割合 (%)", range=[0, 100]),
    )

    return theme.apply_layout(fig, title="売上集中度カーブ", hovermode="closest")


def リピート回数別の顧客数(df):
    """リピート回数の区分ごとの顧客数。顧客区分で色分けしたグループ棒。"""
    if df.empty:
        return theme.empty_figure()

    # 区分の並び順は決め打ち。回数の少ない方から並べる
    区分の並び = ["1回", "2回", "3〜5回", "6〜10回", "11回以上"]

    fig = go.Figure()

    区分一覧 = sorted(df["customer_type"].unique())
    for 顧客区分 in 区分一覧:
        その区分 = df[df["customer_type"] == 顧客区分]

        # 並び順どおりに値を取り出す。無い区分は0にする
        件数の対応表 = {}
        for _, 行 in その区分.iterrows():
            件数の対応表[行["repeat_group"]] = 行["customer_count"]

        値一覧 = []
        for 区分名 in 区分の並び:
            値一覧.append(件数の対応表.get(区分名, 0))

        fig.add_bar(
            x=区分の並び,
            y=値一覧,
            name=顧客区分,
            marker_color=theme.CUSTOMER_COLORS.get(顧客区分, theme.GRAY),
            hovertemplate="%{x} / " + 顧客区分 + "<br>%{y:,}人・社<extra></extra>",
        )

    fig.update_layout(
        barmode="group",
        xaxis=dict(title="契約回数"),
        yaxis=dict(title="顧客数", rangemode="tozero"),
    )

    return theme.apply_layout(fig, title="リピート回数別 顧客数")


def 地域別売上(df):
    """地域別の売上。棒の色を売上の大きさで塗る。

    色の濃さでも大小が分かるようにして、棒の長さと二重に伝える。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure(
        go.Bar(
            x=df["region"],
            y=df["revenue"],
            marker=dict(
                color=df["revenue"],
                colorscale=theme.HEATMAP_SCALE,
                showscale=False,
            ),
            customdata=df["contract_count"],
            hovertemplate="%{x}<br>売上 %{y:,.0f}円<br>契約 %{customdata:,}件<extra></extra>",
        )
    )

    fig.update_layout(
        xaxis=dict(title=None, tickangle=-30),
        yaxis=dict(title="売上 (円)", rangemode="tozero"),
    )

    return theme.apply_layout(fig, title="地域別 売上", showlegend=False)


def 顧客セグメント(df):
    """契約数 × 売上 の散布図。顧客区分で色分けする。

    右上ほど「よく借りて金額も大きい」顧客。
    法人が右上に固まり、個人が左下に密集する形になる。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    区分一覧 = sorted(df["customer_type"].unique())
    for 顧客区分 in 区分一覧:
        その区分 = df[df["customer_type"] == 顧客区分]

        fig.add_scatter(
            x=その区分["contract_count"],
            y=その区分["revenue"],
            name=顧客区分,
            mode="markers",
            marker=dict(
                size=9,
                color=theme.CUSTOMER_COLORS.get(顧客区分, theme.GRAY),
                opacity=0.7,
                line=dict(width=0.5, color="white"),
            ),
            customdata=その区分["customer_name"],
            hovertemplate=(
                "%{customdata}<br>契約 %{x:,}件<br>累計売上 %{y:,.0f}円<extra></extra>"
            ),
        )

    fig.update_layout(
        xaxis=dict(title="契約数 (件)", rangemode="tozero"),
        yaxis=dict(title="累計売上 (円)", rangemode="tozero"),
    )

    return theme.apply_layout(
        fig, title="顧客セグメント (契約数 × 累計売上)", hovermode="closest"
    )
