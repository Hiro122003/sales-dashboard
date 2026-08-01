"""画面2 (商品分析) のグラフ。

**このファイルが扱う売上はすべて line_total のみで配送料を含まない。**
配送料は契約単位の費目で商品に紐づかないため。
3カテゴリを足しても総売上 (20.1億) にならず 19.78億になる。差が配送料。
"""

import plotly.graph_objects as go

from .. import theme


def _カテゴリの色を並べる(カテゴリ一覧):
    """カテゴリの並びに対応する色のリストを作る。

    色は theme の辞書から引く。ここで16進数を書かない。
    """
    色一覧 = []
    for カテゴリ in カテゴリ一覧:
        色一覧.append(theme.CATEGORY_COLORS.get(カテゴリ, theme.GRAY))
    return 色一覧


def ABC分析(df):
    """商品別ABC分析のパレート図。棒 = 売上、折れ線 = 累積構成比 (右軸)。

    累積80%までがA、95%までがB、残りがC。
    棒の色はランクで塗り分ける (ABC_COLORS)。
    """
    if df.empty:
        return theme.empty_figure()

    棒の色 = []
    for ランク in df["abc"]:
        棒の色.append(theme.ABC_COLORS.get(ランク, theme.GRAY))

    fig = go.Figure()

    fig.add_bar(
        x=df["product_name"],
        y=df["revenue"],
        name="売上",
        marker_color=棒の色,
        hovertemplate="%{x}<br>売上 %{y:,.0f}円<extra></extra>",
    )

    fig.add_scatter(
        x=df["product_name"],
        y=df["cumulative_share"],
        name="累積構成比",
        mode="lines+markers",
        yaxis="y2",
        line=dict(color=theme.DARK, width=2),
        marker=dict(size=5),
        hovertemplate="%{x}<br>累積 %{y:.1f}%<extra></extra>",
    )

    # A/B の区切りが目で分かるように補助線を引く
    fig.add_hline(
        y=80,
        yref="y2",
        line=dict(color=theme.GRAY, width=1, dash="dot"),
        annotation_text="80% (A/B の境)",
        annotation_position="right",
        annotation_font=dict(size=10, color=theme.GRAY),
    )

    fig.update_layout(
        yaxis=dict(title="売上 (円)", rangemode="tozero"),
        yaxis2=dict(
            title="累積構成比 (%)",
            overlaying="y",
            side="right",
            range=[0, 105],
            showgrid=False,
        ),
        xaxis=dict(tickangle=-40),
    )

    return theme.apply_layout(fig, title="商品別 ABC分析 (パレート図)", height=460)


def カテゴリ別売上構成(df):
    """カテゴリ別の売上構成。ドーナツ。

    中央に合計を出す。この合計は明細計であって総売上ではない (配送料を含まない)。
    """
    if df.empty:
        return theme.empty_figure()

    合計 = 0
    for 金額 in df["revenue"]:
        合計 += 金額

    fig = go.Figure(
        go.Pie(
            labels=df["category"],
            values=df["revenue"],
            hole=0.55,
            marker=dict(colors=_カテゴリの色を並べる(df["category"])),
            textinfo="label+percent",
            hovertemplate="%{label}<br>%{value:,.0f}円 (%{percent})<extra></extra>",
            sort=False,
        )
    )

    fig.add_annotation(
        text=f"明細計<br><b>{theme.format_yen(合計)}</b>",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(family=theme.JP_FONT, size=14, color=theme.DARK),
    )

    return theme.apply_layout(
        fig, title="カテゴリ別 売上構成", hovermode="closest", showlegend=False
    )


def 顧客区分とカテゴリ(df):
    """顧客区分 × カテゴリ の積み上げ棒。

    機材は法人にしか現れず、個人は家具・家電だけになる。
    棒の高さの差だけでなく「そもそも積まれていない」ことが見える形にする。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    # カテゴリごとに系列を作る。色は必ず辞書から引く
    カテゴリ一覧 = sorted(df["category"].unique())
    for カテゴリ in カテゴリ一覧:
        そのカテゴリ = df[df["category"] == カテゴリ]

        fig.add_bar(
            x=そのカテゴリ["customer_type"],
            y=そのカテゴリ["revenue"],
            name=カテゴリ,
            marker_color=theme.CATEGORY_COLORS.get(カテゴリ, theme.GRAY),
            hovertemplate="%{x} / " + カテゴリ + "<br>%{y:,.0f}円<extra></extra>",
        )

    fig.update_layout(
        barmode="stack",
        yaxis=dict(title="売上 (円)", rangemode="tozero"),
        xaxis=dict(title=None),
    )

    return theme.apply_layout(fig, title="顧客区分 × カテゴリ の売上")


def 商品の売上と数量(df):
    """商品別の売上 × 数量。バブルの大きさが明細数。

    右下に来るほど「数は出るが単価が安い」、
    左上に来るほど「数は少ないが高額」商品になる。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    # バブルの大きさを見やすい範囲に収める。
    # sizeref は「値いくつで1ピクセルか」の基準になる
    最大の明細数 = df["item_count"].max()
    大きさの基準 = 2.0 * 最大の明細数 / (45.0**2)

    カテゴリ一覧 = sorted(df["category"].unique())
    for カテゴリ in カテゴリ一覧:
        そのカテゴリ = df[df["category"] == カテゴリ]

        fig.add_scatter(
            x=そのカテゴリ["quantity"],
            y=そのカテゴリ["revenue"],
            name=カテゴリ,
            mode="markers+text",
            text=そのカテゴリ["product_name"],
            textposition="top center",
            textfont=dict(size=9, color=theme.GRAY),
            marker=dict(
                size=そのカテゴリ["item_count"],
                sizemode="area",
                sizeref=大きさの基準,
                sizemin=4,
                color=theme.CATEGORY_COLORS.get(カテゴリ, theme.GRAY),
                opacity=0.75,
                line=dict(width=1, color="white"),
            ),
            hovertemplate=(
                "%{text}<br>数量 %{x:,}<br>売上 %{y:,.0f}円"
                "<br>明細数 %{marker.size:,}件<extra></extra>"
            ),
        )

    fig.update_layout(
        xaxis=dict(title="数量 (台)", rangemode="tozero"),
        yaxis=dict(title="売上 (円)", rangemode="tozero"),
    )

    return theme.apply_layout(
        fig, title="商品別 売上 × 数量 (バブル = 明細数)", height=480, hovermode="closest"
    )


def カテゴリ別の稼働台数(df):
    """カテゴリ別の稼働台数の推移。積み上げエリア。

    金額ではなく台数。契約が動いている月にその契約の数量を数えている。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    カテゴリ一覧 = sorted(df["category"].unique())
    for カテゴリ in カテゴリ一覧:
        そのカテゴリ = df[df["category"] == カテゴリ]
        そのカテゴリ = そのカテゴリ.sort_values("month")

        fig.add_scatter(
            x=そのカテゴリ["month"],
            y=そのカテゴリ["unit_count"],
            name=カテゴリ,
            mode="lines",
            stackgroup="稼働台数",  # 同じ名前の系列が積み上がる
            line=dict(width=0.5, color=theme.CATEGORY_COLORS.get(カテゴリ, theme.GRAY)),
            fillcolor=theme.CATEGORY_COLORS.get(カテゴリ, theme.GRAY),
            hovertemplate="%{x} / " + カテゴリ + "<br>%{y:,}台<extra></extra>",
        )

    fig.update_layout(yaxis=dict(title="稼働台数 (台)", rangemode="tozero"))

    return theme.apply_layout(fig, title="カテゴリ別 稼働台数の推移")


def 商品と月のヒートマップ(df):
    """商品 × 月 の売上ヒートマップ。契約ベース。"""
    if df.empty:
        return theme.empty_figure()

    月一覧 = sorted(df["month"].unique())

    # 売上の多い商品を上に並べる
    商品ごとの合計 = df.groupby("product_name")["revenue"].sum()
    商品ごとの合計 = 商品ごとの合計.sort_values(ascending=False)
    商品一覧 = list(商品ごとの合計.index)

    # (商品, 月) → 売上 の対応表にしてから並べ直す
    売上表 = {}
    for _, 行 in df.iterrows():
        売上表[(行["product_name"], 行["month"])] = 行["revenue"]

    z値 = []
    for 商品 in 商品一覧:
        商品1行ぶん = []
        for 月 in 月一覧:
            商品1行ぶん.append(売上表.get((商品, 月)))
        z値.append(商品1行ぶん)

    fig = go.Figure(
        go.Heatmap(
            z=z値,
            x=月一覧,
            y=商品一覧,
            colorscale=theme.HEATMAP_SCALE,
            hovertemplate="%{y}<br>%{x}<br>%{z:,.0f}円<extra></extra>",
            colorbar=dict(title="売上 (円)"),
        )
    )

    fig.update_layout(yaxis=dict(autorange="reversed"))

    return theme.apply_layout(
        fig,
        title="商品 × 月 の売上ヒートマップ",
        height=560,
        hovermode="closest",
        showlegend=False,
    )
