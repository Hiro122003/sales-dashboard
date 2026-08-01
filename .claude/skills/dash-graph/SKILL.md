---
name: dash-graph
description: Dashダッシュボードにグラフを1つ追加する定型手順。「グラフを追加して」「画面◯を作って」「パレート図を載せて」「ヒートマップを作って」「フィルタに連動させて」と言われたら必ず参照する。全31個のグラフを同じ構造で作り、集計ロジックの重複と配色のバラつきを防ぐために使う。
---

# Dashグラフ追加の手順

このダッシュボードは全31個のグラフを持つ。**同じ構造で作らないと保守できなくなる。**
1つ追加するたびに以下の順で進める。

## 責務の分離

```
services/     集計する      DataFrame を返す。Plotlyを知らない
    ↓
figures/      図を作る      DataFrame を受け取り go.Figure を返す。DBを知らない
    ↓
pages/        置く          レイアウトに配置する
callbacks/    つなぐ        フィルタの変更を figures に流す
```

**この境界を越えない。** figures の中で集計しない。services の中で色を決めない。

## 手順

### 1. services に集計関数を書く

```python
# backend/app/services/products.py

def abc分析(filters: Filters) -> pd.DataFrame:
    # 粒度: 明細 (1行 = 1明細)
    # 金額: line_total のみ (配送料は含めない)
    ...
    return df
```

集計を書いたら **`check-aggregation` skill の手順で検算する。** テストも追加する。

### 2. figures に図を作る純粋関数を書く

```python
# backend/app/dashboard/figures/products.py
from ..theme import COLORS, apply_layout

def abc_pareto(df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_bar(x=df["product_name"], y=df["revenue"], marker_color=COLORS["primary"])
    ...
    return apply_layout(fig, title="商品別 ABC分析")
```

守ること:

- **引数は DataFrame だけ。** 関数の中でDBやAPIを呼ばない
- **色は `theme.py` の定数を使う。** `"#4C78A8"` のような直書きをしない
- **`apply_layout()` を通す。** フォント・余白・凡例位置を全グラフで揃えるため

### 3. theme.py を使う

配色・フォント・共通レイアウトは `dashboard/theme.py` に集約されている。
新しい色が必要になったら、グラフ側で決めずに `theme.py` に追加する。

日本語フォントは `"Meiryo, sans-serif"`。`apply_layout()` が適用する。

**意味を持つ色は辞書から引く。** 同じカテゴリがグラフによって違う色になってはいけない。

```python
from ..theme import CATEGORY_COLORS, CUSTOMER_COLORS, STATUS_COLORS, ABC_COLORS

# ✅ 正しい
fig.add_bar(x=df["商品カテゴリ"], y=df["売上"],
            marker_color=[CATEGORY_COLORS[c] for c in df["商品カテゴリ"]])

# ❌ ダメ
fig.add_bar(x=..., y=..., marker_color="#4C78A8")
```

| 辞書 | 対象 |
|---|---|
| `CATEGORY_COLORS` | 家具 / 家電 / 機材 |
| `CUSTOMER_COLORS` | 個人 / 法人 |
| `STATUS_COLORS` | 返却済 / 契約中 / 延長 |
| `ABC_COLORS` | A / B / C |
| `BASIS_COLORS` | 契約ベース / 按分ベース |

### 4. pages にレイアウトを追加する

```python
dcc.Graph(id="abc-pareto")
```

### 5. callbacks でフィルタにつなぐ

フィルタは `dcc.Store(id="filter-store", storage_type="session")` に入っており、
**全画面で共有されている**。共通フィルタ6種をすべて入力に取る。

```python
@callback(
    Output("abc-pareto", "figure"),
    Input("filter-store", "data"),      # 期間/基準/顧客区分/カテゴリ/地域/契約期間
)
def update_abc(filters):
    df = products.abc分析(Filters(**filters))
    return abc_pareto(df)
```

`filter-store` の中身:

```python
{
    "date_from": "2024-04", "date_to": "2026-03",
    "basis": "accrual",              # contract | accrual
    "customer_type": ["個人", "法人"],
    "category": ["家具", "家電", "機材"],
    "region": [],                    # 空リスト = 絞り込みなし
    "rental_months": [],             # 空リスト = 絞り込みなし
}
```

**空リストは「絞り込みなし」。** `None` と空リストを混在させない。

**DashからHTTP経由で自分のAPIを叩かない。** 同一プロセスなので services を直接呼ぶ。

### 6. notebook 02 と数字を突き合わせる

02に元になったグラフがある場合、**フィルタ全解除の状態で同じ数字が出ることを確認する。**
違っていたら集計かフィルタのどちらかが間違っている。

## 完了チェックリスト

- [ ] services に集計関数があり、figures から集計ロジックが消えている
- [ ] `check-aggregation` の正解値と一致する
- [ ] テストを追加した
- [ ] 色が `theme.py` 経由になっている (直書きしていない)
- [ ] 意味を持つカテゴリは色の辞書から引いている (他のグラフと同じ色になる)
- [ ] `apply_layout()` を通している
- [ ] 共通フィルタ6種すべてを入力に取っている
- [ ] 空リストのフィルタを「絞り込みなし」として扱っている
- [ ] フィルタを動かして再描画されることをブラウザで確認した
- [ ] 日本語が豆腐 (□) になっていない
- [ ] notebook 02 と数字が一致する (該当する場合)

## コードの書き方

このプロジェクトのオーナーは Python/pandas 学習中。**読んで追えることを優先する。**

- 1行1操作。途中結果は変数に置く
- 多段のメソッドチェーンを書かない
- なぜその処理が必要かをコメントで書く
- 迷ったら冗長な方を選ぶ

## 参照

- `notebooks/02_analysis.ipynb` — グラフ14個の原型
- `docs/requirements-design.md` 1.5節 — グラフ31個の一覧
- `CLAUDE.md` — アーキテクチャとデータの扱い方
