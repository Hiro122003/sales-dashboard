"""Dashダッシュボード。

責務の分離を守ること:

    services/     集計する    データを返す。Plotlyを知らない
        ↓
    figures/      図を作る    DataFrameを受け取り go.Figure を返す。DBを知らない
        ↓
    pages/        置く        レイアウトに配置する
    callbacks/    つなぐ      フィルタの変更を figures に流す

figures の中で集計しない。services の中で色を決めない。

**DashからHTTP経由で自分のAPIを叩かない。** 同一プロセスなので services を直接呼ぶ。
"""
