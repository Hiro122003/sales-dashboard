"""画面1 (売上サマリー) のグラフ。

どの関数も DataFrame を受け取って go.Figure を返すだけ。
集計はしない (services/revenue.py の担当)。
"""

import plotly.graph_objects as go

from .. import theme

# 年度内の月の並び (4月始まり)。fiscal_month 1〜12 に対応する
FISCAL_MONTH_LABELS = [
    "4月", "5月", "6月", "7月", "8月", "9月",
    "10月", "11月", "12月", "1月", "2月", "3月",
]

# 基準の表示名。凡例とツールチップで使う
BASIS_LABELS = {"contract": "契約ベース", "accrual": "按分ベース"}


def 月次売上(df_主, df_副, basis主):
    """月次売上。棒 = 選んだ基準、折れ線 = もう一方の基準 (2軸)。

    引数:
        df_主   … 選んでいる基準の月次 (month, revenue)
        df_副   … もう一方の基準の月次
        basis主 … "contract" か "accrual"

    2軸にするのは、契約ベースと按分ベースで金額の桁が違うため。
    契約ベースは契約日にその契約の総額を全部立てるので山が高くなり、
    按分ベースは月々に散らばるので低く平らになる。
    同じ軸に置くと按分ベースが潰れて読めない。
    """
    if df_主.empty:
        return theme.empty_figure()

    主の名前 = BASIS_LABELS[basis主]
    副の基準 = "accrual" if basis主 == "contract" else "contract"
    副の名前 = BASIS_LABELS[副の基準]

    fig = go.Figure()

    # 棒: 選んでいる基準。こちらを主役にする
    fig.add_bar(
        x=df_主["month"],
        y=df_主["revenue"],
        name=主の名前,
        marker_color=theme.BASIS_COLORS[主の名前],
        hovertemplate="%{x}<br>" + 主の名前 + " %{y:,.0f}円<extra></extra>",
    )

    # 折れ線: もう一方の基準。比較のために薄く重ねる
    if not df_副.empty:
        fig.add_scatter(
            x=df_副["month"],
            y=df_副["revenue"],
            name=副の名前,
            mode="lines+markers",
            yaxis="y2",
            line=dict(color=theme.BASIS_COLORS[副の名前], width=2),
            marker=dict(size=5),
            hovertemplate="%{x}<br>" + 副の名前 + " %{y:,.0f}円<extra></extra>",
        )

    fig.update_layout(
        yaxis=dict(title=f"{主の名前} (円)", rangemode="tozero"),
        yaxis2=dict(
            title=f"{副の名前} (円)",
            overlaying="y",
            side="right",
            rangemode="tozero",
            showgrid=False,
        ),
        xaxis=dict(title=None),
    )

    return theme.apply_layout(fig, title="月次売上")


def 認識売上の内訳(df):
    """月ごとの月額と初期費用。積み上げ棒。

    初期費用 (取付費 + 配送料) は契約の初月にだけ立つので、
    新規契約が多い月ほど橙の帯が厚くなる。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    fig.add_bar(
        x=df["month"],
        y=df["月額"],
        name="月額 (継続収益)",
        marker_color=theme.PRIMARY,
        hovertemplate="%{x}<br>月額 %{y:,.0f}円<extra></extra>",
    )
    fig.add_bar(
        x=df["month"],
        y=df["初期費用"],
        name="初期費用 (取付費+配送料)",
        marker_color=theme.SUB,
        hovertemplate="%{x}<br>初期費用 %{y:,.0f}円<extra></extra>",
    )

    fig.update_layout(
        barmode="stack",
        yaxis=dict(title="認識売上 (円)", rangemode="tozero"),
    )

    return theme.apply_layout(fig, title="認識売上の内訳 (月額 vs 初期費用)")


def 年度別の月次推移(df):
    """年度ごとの月次売上を重ねた折れ線。前年同月比を目で見るためのグラフ。

    x軸は年度内の並び (4月始まり) にする。
    暦の月順にすると年度の途中で切れて比較できなくなる。
    """
    if df.empty:
        return theme.empty_figure()

    fig = go.Figure()

    年度一覧 = sorted(df["fiscal_year"].unique())
    for 年度 in 年度一覧:
        その年度 = df[df["fiscal_year"] == 年度]
        その年度 = その年度.sort_values("fiscal_month")

        # 年度の色は theme に固定してある。未知の年度なら基本色にする
        色 = theme.FISCAL_COLORS.get(年度, theme.PRIMARY)

        ラベル = []
        for 並び番号 in その年度["fiscal_month"]:
            ラベル.append(FISCAL_MONTH_LABELS[並び番号 - 1])

        fig.add_scatter(
            x=ラベル,
            y=その年度["revenue"],
            name=f"FY{年度}",
            mode="lines+markers",
            line=dict(color=色, width=2.5),
            marker=dict(size=6),
            hovertemplate=f"FY{年度} %{{x}}<br>%{{y:,.0f}}円<extra></extra>",
        )

    fig.update_layout(
        xaxis=dict(title="年度内の月 (4月始まり)", categoryorder="array", categoryarray=FISCAL_MONTH_LABELS),
        yaxis=dict(title="売上 (円)", rangemode="tozero"),
    )

    return theme.apply_layout(fig, title="年度別 月次推移 (前年同月比)")


def 年度と月のヒートマップ(df):
    """年度 × 月 の売上ヒートマップ。季節性と年度差を一度に見る。"""
    if df.empty:
        return theme.empty_figure()

    年度一覧 = sorted(df["fiscal_year"].unique())

    # 行 = 年度、列 = 年度内の月 の表を作る。
    # ピボットを使わず、明示的に組み立てて何を置いているか分かるようにする
    z値 = []
    for 年度 in 年度一覧:
        その年度 = df[df["fiscal_year"] == 年度]

        # 並び番号 → 売上 の対応表にしてから12ヶ月ぶん並べ直す
        月ごとの売上 = {}
        for _, 行 in その年度.iterrows():
            月ごとの売上[行["fiscal_month"]] = 行["revenue"]

        年度1本ぶん = []
        for 並び番号 in range(1, 13):
            年度1本ぶん.append(月ごとの売上.get(並び番号))
        z値.append(年度1本ぶん)

    fig = go.Figure(
        go.Heatmap(
            z=z値,
            x=FISCAL_MONTH_LABELS,
            y=[f"FY{年度}" for 年度 in 年度一覧],
            colorscale=theme.HEATMAP_SCALE,
            hovertemplate="%{y} %{x}<br>%{z:,.0f}円<extra></extra>",
            colorbar=dict(title="売上 (円)"),
        )
    )

    fig.update_layout(yaxis=dict(autorange="reversed"))

    # ヒートマップは x が揃わないので x unified にしない
    return theme.apply_layout(
        fig, title="年度 × 月 の売上ヒートマップ", hovermode="closest", showlegend=False
    )


def 年度の増減分解(df, fy2024合計, fy2025合計):
    """FY2024 → FY2025 の増減をカテゴリ別に分解したウォーターフォール。

    配送料はカテゴリに按分せず単独の項目として並べる
    (按分すると元データに無い情報を作ることになるため)。
    """
    if df.empty:
        return theme.empty_figure()

    ラベル = ["FY2024"]
    測定 = ["absolute"]
    値 = [fy2024合計]

    for _, 行 in df.iterrows():
        ラベル.append(行["項目"])
        測定.append("relative")
        値.append(行["増減"])

    ラベル.append("FY2025")
    測定.append("total")
    値.append(fy2025合計)

    # 棒の上に出す文字。増減の項目だけ符号を付けて「増えたのか減ったのか」を分かるようにする
    表示文字 = []
    for 種類, 金額 in zip(測定, 値):
        if 種類 == "relative":
            表示文字.append(f"{金額:+,.0f}")
        else:
            表示文字.append(f"{金額:,.0f}")

    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=測定,
            x=ラベル,
            y=値,
            text=表示文字,
            textposition="outside",
            increasing=dict(marker=dict(color=theme.UP)),
            decreasing=dict(marker=dict(color=theme.DOWN)),
            totals=dict(marker=dict(color=theme.PRIMARY)),
            connector=dict(line=dict(color=theme.GRAY, width=1)),
            hovertemplate="%{x}<br>%{y:,.0f}円<extra></extra>",
        )
    )

    fig.update_layout(yaxis=dict(title="売上 (円)"))

    return theme.apply_layout(
        fig, title="FY2024 → FY2025 の増減分解", hovermode="closest", showlegend=False
    )
