"""画面5 (併売分析) のグラフ。

どの関数も受け取ったデータから go.Figure を作るだけ。集計はしない。
"""

import math

import plotly.graph_objects as go

from .. import theme


def 共起行列(共起):
    """商品の共起ヒートマップ。同じ契約で一緒に借りられた回数。

    引数の 共起 は services.ml.get_cooccurrence() の戻り値。

    対角成分 (単体の出現回数) は0にしてある。
    そのままだと値が大きすぎて他のマスが真っ白に見えてしまうため。
    """
    商品一覧 = 共起["products"]

    if not 商品一覧:
        return theme.empty_figure()

    # 商品数によって高さを変える。22商品だと正方形に近い方が読みやすい
    高さ = max(420, 26 * len(商品一覧) + 180)

    fig = go.Figure(
        go.Heatmap(
            z=共起["matrix"],
            x=商品一覧,
            y=商品一覧,
            colorscale=theme.HEATMAP_SCALE,
            hovertemplate="%{y} と %{x}<br>同じ契約に %{z:,}回<extra></extra>",
            colorbar=dict(title="共起回数"),
        )
    )

    fig.update_layout(
        xaxis=dict(tickangle=-45),
        yaxis=dict(autorange="reversed"),
    )

    return theme.apply_layout(
        fig,
        title=f"商品の共起行列 ({len(商品一覧)} × {len(商品一覧)})",
        height=高さ,
        hovermode="closest",
        showlegend=False,
    )


def ルールの分布(ルール一覧):
    """support × confidence の散布図。点の大きさが lift。

    左上に行くほど「めったに出ないが、出たときの確度は高い」ルール。
    右に行くほどよくある組み合わせ。
    顧客区分で色を分ける。
    """
    if not ルール一覧:
        return theme.empty_figure()

    # 点の大きさの基準。lift が大きいほど大きく描く
    最大のlift = 0
    for ルール in ルール一覧:
        if ルール["lift"] > 最大のlift:
            最大のlift = ルール["lift"]

    大きさの基準 = 2.0 * 最大のlift / (28.0**2) if 最大のlift else 1

    区分一覧 = []
    for ルール in ルール一覧:
        区分 = ルール.get("customer_type") or "全体"
        if 区分 not in 区分一覧:
            区分一覧.append(区分)
    区分一覧.sort()

    fig = go.Figure()

    for 区分 in 区分一覧:
        その区分 = []
        for ルール in ルール一覧:
            if (ルール.get("customer_type") or "全体") == 区分:
                その区分.append(ルール)

        色 = theme.CUSTOMER_COLORS.get(区分, theme.PRIMARY)

        説明 = []
        for ルール in その区分:
            説明.append(f"{ルール['antecedents']} → {ルール['consequents']}")

        fig.add_scatter(
            x=[ルール["support"] for ルール in その区分],
            y=[ルール["confidence"] for ルール in その区分],
            name=区分,
            mode="markers",
            text=説明,
            marker=dict(
                size=[ルール["lift"] for ルール in その区分],
                sizemode="area",
                sizeref=大きさの基準,
                sizemin=3,
                color=色,
                opacity=0.55,
                line=dict(width=0.5, color="white"),
            ),
            hovertemplate=(
                "%{text}<br>支持度 %{x:.3f}<br>確信度 %{y:.3f}"
                "<br>リフト %{marker.size:.2f}<extra></extra>"
            ),
        )

    fig.update_layout(
        xaxis=dict(title="支持度 (support) — その組み合わせが出る契約の割合"),
        yaxis=dict(title="確信度 (confidence)", rangemode="tozero"),
    )

    return theme.apply_layout(
        fig,
        title="ルールの分布 (点の大きさ = リフト)",
        height=460,
        hovermode="closest",
    )


def 併売ネットワーク(ルール一覧, 単体の出現回数, 上位=25):
    """リフトの高い組み合わせを線で結んだネットワーク図。

    商品を円周上に並べ、関係の強い組み合わせを線でつなぐ。
    線が太いほどリフトが高い。

    ★1対1のルールだけを使う★
    「A,B → C」のような複数商品のルールまで線にすると、
    どの2つを結べばよいか決まらず図が読めなくなるため。
    """
    if not ルール一覧:
        return theme.empty_figure()

    # --- 1対1のルールだけ取り出し、A→B と B→A を1本にまとめる ---
    辺の候補 = {}
    for ルール in ルール一覧:
        if len(ルール["antecedent_items"]) != 1:
            continue
        if len(ルール["consequent_items"]) != 1:
            continue

        商品A = ルール["antecedent_items"][0]
        商品B = ルール["consequent_items"][0]

        # 向きを無視して同じ組み合わせとして扱う
        キー = tuple(sorted([商品A, 商品B]))

        # 同じ組み合わせが2方向あるので、リフトの高い方を残す
        if キー not in 辺の候補 or ルール["lift"] > 辺の候補[キー]["lift"]:
            辺の候補[キー] = ルール

    辺一覧 = list(辺の候補.values())
    辺一覧.sort(key=lambda r: r["lift"], reverse=True)
    辺一覧 = 辺一覧[:上位]

    if not 辺一覧:
        return theme.empty_figure("1対1のルールがありません")

    # --- 図に出す商品を集める ---
    商品一覧 = []
    for ルール in 辺一覧:
        for 商品 in [ルール["antecedent_items"][0], ルール["consequent_items"][0]]:
            if 商品 not in 商品一覧:
                商品一覧.append(商品)
    商品一覧.sort()

    # --- 円周上に等間隔で並べる ---
    位置 = {}
    for 番号, 商品 in enumerate(商品一覧):
        角度 = 2 * math.pi * 番号 / len(商品一覧)
        位置[商品] = (math.cos(角度), math.sin(角度))

    fig = go.Figure()

    # --- 辺を引く。リフトが高いほど太く濃く ---
    最大のlift = 辺一覧[0]["lift"]

    for ルール in 辺一覧:
        商品A = ルール["antecedent_items"][0]
        商品B = ルール["consequent_items"][0]
        xA, yA = 位置[商品A]
        xB, yB = 位置[商品B]

        太さ = 0.6 + 3.4 * (ルール["lift"] / 最大のlift)
        濃さ = 0.15 + 0.55 * (ルール["lift"] / 最大のlift)

        fig.add_scatter(
            x=[xA, xB],
            y=[yA, yB],
            mode="lines",
            line=dict(width=太さ, color=f"rgba(76, 120, 168, {濃さ:.2f})"),
            hoverinfo="skip",
            showlegend=False,
        )

    # --- 節点を置く。よく出る商品ほど大きく ---
    最大の出現 = 1
    for 商品 in 商品一覧:
        if 単体の出現回数.get(商品, 0) > 最大の出現:
            最大の出現 = 単体の出現回数[商品]

    節点の大きさ = []
    for 商品 in 商品一覧:
        割合 = 単体の出現回数.get(商品, 0) / 最大の出現
        節点の大きさ.append(14 + 22 * 割合)

    fig.add_scatter(
        x=[位置[商品][0] for 商品 in 商品一覧],
        y=[位置[商品][1] for 商品 in 商品一覧],
        mode="markers+text",
        text=商品一覧,
        textposition="top center",
        textfont=dict(size=10, color=theme.DARK),
        marker=dict(
            size=節点の大きさ,
            color=theme.ACCENT,
            opacity=0.85,
            line=dict(width=1.5, color="white"),
        ),
        customdata=[単体の出現回数.get(商品, 0) for 商品 in 商品一覧],
        hovertemplate="%{text}<br>契約数 %{customdata:,}件<extra></extra>",
        showlegend=False,
    )

    # 軸は意味を持たないので消す
    fig.update_xaxes(visible=False, range=[-1.35, 1.35])
    fig.update_yaxes(visible=False, range=[-1.3, 1.3], scaleanchor="x", scaleratio=1)

    return theme.apply_layout(
        fig,
        title=f"併売ネットワーク (リフト上位{len(辺一覧)}組)",
        height=560,
        hovermode="closest",
        showlegend=False,
    )
