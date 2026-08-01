"""画面4 (稼働・継続) のグラフ。

★延長率のグラフは必ず2系列を並べる★

このデータには打ち切り (censoring) がある。36ヶ月契約は422件すべてが契約中で、
データ期間内に1件も終わっていない。延長率0%は「延長しなかった」ではなく
「まだ分からない」。片方だけ出すと誤読を招くので、
「全契約」と「返却済+延長のみ」を必ず並べて描く。
"""

import plotly.graph_objects as go

from .. import theme


def 稼働台数の推移(df):
    """稼働台数 (エリア) と稼働契約数 (折れ線) の推移。2軸。

    台数と契約数は単位が違うので軸を分ける。
    1契約に複数の明細があるため、台数のほうが常に大きくなる。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    fig.add_scatter(
        x=df["month"],
        y=df["unit_count"],
        name="稼働台数",
        mode="lines",
        fill="tozeroy",
        line=dict(width=1, color=theme.PRIMARY),
        fillcolor="rgba(76, 120, 168, 0.25)",
        hovertemplate="%{x}<br>稼働台数 %{y:,}台<extra></extra>",
    )

    fig.add_scatter(
        x=df["month"],
        y=df["contract_count"],
        name="稼働契約数",
        mode="lines",
        yaxis="y2",
        line=dict(width=2.5, color=theme.ACCENT),
        hovertemplate="%{x}<br>稼働契約数 %{y:,}件<extra></extra>",
    )

    fig.update_layout(
        yaxis=dict(title="稼働台数 (台)", rangemode="tozero"),
        yaxis2=dict(
            title="稼働契約数 (件)",
            overlaying="y",
            side="right",
            rangemode="tozero",
            showgrid=False,
        ),
    )

    return theme.apply_layout(fig, title="稼働台数・稼働契約数の推移")


def 契約期間別の延長率(df):
    """契約期間別の延長率。**2つの母集団を並べたグループ棒。**

    全契約      … 延長 / 全契約。まだ結果の出ていない「契約中」を分母に含む
    返却済+延長 … 延長 / (返却済 + 延長)。結果が確定した契約だけ

    全契約だけ見ると 13.2% → 0% と右下がりに見えるが、これは打ち切りによる見かけ。
    確定分だけなら11〜14%で横ばいになり、契約期間との相関は消える。
    """
    if df.empty:
        return theme.empty_figure()

    ラベル = []
    for 月数 in df["rental_months"]:
        ラベル.append(f"{月数}ヶ月")

    fig = go.Figure()

    fig.add_bar(
        x=ラベル,
        y=df["rate_all"],
        name="全契約 (契約中を分母に含む)",
        marker_color=theme.LIGHT,
        customdata=df["total_count"],
        hovertemplate="%{x}<br>全契約での延長率 %{y:.2f}%<br>母数 %{customdata:,}件<extra></extra>",
    )

    # rate_settled は確定した契約が0件だと None。棒は描かれず穴があく (それが正しい)
    fig.add_bar(
        x=ラベル,
        y=df["rate_settled"],
        name="返却済 + 延長のみ (結果が確定した契約)",
        marker_color=theme.ACCENT,
        customdata=df["settled_count"],
        hovertemplate="%{x}<br>確定分での延長率 %{y:.2f}%<br>母数 %{customdata:,}件<extra></extra>",
    )

    # 確定分が0件の区分に「まだ分からない」と書き添える。
    # 棒が無いことを「0%」と読まれないようにするため
    #
    # iterrows() は行を1つのSeriesにまとめる。この表は数値列しか無いため
    # 型が float64 に揃えられ、件数が 422.0 のように小数で出てしまう。
    # 表示に使う値は明示的に int に戻す。
    for _, 行 in df.iterrows():
        確定した件数 = int(行["settled_count"])
        if 確定した件数 == 0:
            契約期間 = int(行["rental_months"])
            契約中の件数 = int(行["active_count"])

            fig.add_annotation(
                x=f"{契約期間}ヶ月",
                y=0,
                text=f"未確定<br>({契約中の件数:,}件すべて契約中)",
                showarrow=False,
                yshift=32,
                font=dict(family=theme.JP_FONT, size=10, color=theme.ACCENT),
            )

    fig.update_layout(
        barmode="group",
        xaxis=dict(title="契約期間"),
        yaxis=dict(title="延長率 (%)", rangemode="tozero"),
    )

    return theme.apply_layout(fig, title="契約期間別 延長率 (母集団の取り方で2通り)")


def ステータス構成(df):
    """返却済 / 契約中 / 延長 の構成。ドーナツ。

    「契約中」の割合を見せることが目的。ここが大きいほど、
    延長率は結果がまだ出ていない契約を多く含んでいることになる。
    """
    if df.empty:
        return theme.empty_figure()

    色一覧 = []
    for ステータス in df["status"]:
        色一覧.append(theme.STATUS_COLORS.get(ステータス, theme.GRAY))

    契約数の合計 = 0
    for 件数 in df["contract_count"]:
        契約数の合計 += 件数

    fig = go.Figure(
        go.Pie(
            labels=df["status"],
            values=df["contract_count"],
            hole=0.55,
            marker=dict(colors=色一覧),
            textinfo="label+percent",
            hovertemplate="%{label}<br>%{value:,}件 (%{percent})<extra></extra>",
            sort=False,
        )
    )

    fig.add_annotation(
        text=f"契約数<br><b>{契約数の合計:,}件</b>",
        x=0.5,
        y=0.5,
        showarrow=False,
        font=dict(family=theme.JP_FONT, size=14, color=theme.DARK),
    )

    return theme.apply_layout(
        fig, title="ステータス構成", hovermode="closest", showlegend=False
    )


def 契約期間とカテゴリの延長率(df):
    """契約期間 × カテゴリ の延長率ヒートマップ。

    **確定分 (返却済+延長) の延長率を出す。** 全契約ベースだと打ち切りの影響で
    右へ行くほど薄くなるだけの図になり、読み取れるものが無くなるため。
    確定分が0件のマスは空白になる。
    """
    if df.empty:
        return theme.empty_figure()

    契約期間一覧 = sorted(df["rental_months"].unique())
    カテゴリ一覧 = sorted(df["category"].unique())

    # (契約期間, カテゴリ) → 延長率 の対応表を作ってから並べ直す
    延長率表 = {}
    母数表 = {}
    for _, 行 in df.iterrows():
        キー = (行["rental_months"], 行["category"])
        延長率表[キー] = 行["rate_settled"]
        母数表[キー] = 行["settled_count"]

    z値 = []
    母数 = []
    for カテゴリ in カテゴリ一覧:
        カテゴリ1行ぶん = []
        母数1行ぶん = []
        for 契約期間 in 契約期間一覧:
            カテゴリ1行ぶん.append(延長率表.get((契約期間, カテゴリ)))
            母数1行ぶん.append(母数表.get((契約期間, カテゴリ), 0))
        z値.append(カテゴリ1行ぶん)
        母数.append(母数1行ぶん)

    ラベル = []
    for 月数 in 契約期間一覧:
        ラベル.append(f"{月数}ヶ月")

    fig = go.Figure(
        go.Heatmap(
            z=z値,
            x=ラベル,
            y=カテゴリ一覧,
            customdata=母数,
            colorscale=theme.HEATMAP_SCALE,
            hovertemplate="%{y} / %{x}<br>延長率 %{z:.2f}%<br>母数 %{customdata:,}件<extra></extra>",
            colorbar=dict(title="延長率 (%)"),
            hoverongaps=False,
        )
    )

    return theme.apply_layout(
        fig,
        title="契約期間 × カテゴリ の延長率 (返却済 + 延長のみ)",
        hovermode="closest",
        showlegend=False,
    )


def コホートの継続状況(df):
    """契約月別コホートの継続状況。行 = 契約month、列 = 経過月、値 = 残存率。

    契約は期間いっぱい動く前提なので、曲線の形は契約期間の構成で決まる。
    階段状に落ちるのは、1/3/6/12/24/36ヶ月という区切りがあるため。
    """
    if df.empty:
        return theme.empty_figure()

    コホート一覧 = sorted(df["cohort_month"].unique())
    経過月一覧 = sorted(df["elapsed_month"].unique())

    # 経過月が多すぎると読めないので24ヶ月ぶんに切る
    経過月一覧 = 経過月一覧[:24]

    残存率表 = {}
    件数表 = {}
    for _, 行 in df.iterrows():
        キー = (行["cohort_month"], 行["elapsed_month"])
        残存率表[キー] = 行["retention"]
        件数表[キー] = 行["contract_count"]

    z値 = []
    件数 = []
    for コホート in コホート一覧:
        コホート1行ぶん = []
        件数1行ぶん = []
        for 経過月 in 経過月一覧:
            コホート1行ぶん.append(残存率表.get((コホート, 経過月)))
            件数1行ぶん.append(件数表.get((コホート, 経過月), 0))
        z値.append(コホート1行ぶん)
        件数.append(件数1行ぶん)

    fig = go.Figure(
        go.Heatmap(
            z=z値,
            x=経過月一覧,
            y=コホート一覧,
            customdata=件数,
            colorscale=theme.HEATMAP_SCALE,
            zmin=0,
            zmax=100,
            hovertemplate=(
                "%{y} 開始<br>経過 %{x}ヶ月<br>残存率 %{z:.1f}%"
                "<br>稼働 %{customdata:,}件<extra></extra>"
            ),
            colorbar=dict(title="残存率 (%)"),
            hoverongaps=False,
        )
    )

    fig.update_layout(
        xaxis=dict(title="経過月", dtick=1),
        yaxis=dict(title="契約月 (コホート)", autorange="reversed"),
    )

    return theme.apply_layout(
        fig,
        title="契約月別コホートの継続状況",
        height=620,
        hovermode="closest",
        showlegend=False,
    )
