# -*- coding: utf-8 -*-
r"""
分析結果を PowerPoint レポートとして書き出す。

使い方:
    .\.venv\Scripts\python scripts\export_report.py

出力:
    docs/report/images/*.png                  グラフ画像
    docs/report/レンタル売上分析レポート.pptx    レポート本体

PDFが欲しい場合は、出来上がった pptx を PowerPoint で開いて
「名前を付けて保存」→「PDF」を選ぶ。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # 画面表示せずファイルに書き出すモード

import matplotlib.pyplot as plt
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import seaborn as sns
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

# ------------------------------------------------------------------
# 設定
# ------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "レンタル売上データ.xlsx"
REPORT_DIR = PROJECT_ROOT / "docs" / "report"
IMAGE_DIR = REPORT_DIR / "images"
PPTX_PATH = REPORT_DIR / "レンタル売上分析レポート.pptx"

IMAGE_DIR.mkdir(parents=True, exist_ok=True)

JP_FONT = "Meiryo"

# 配色 (dashboard/theme.py の原型)
COLOR_PRIMARY = "#4C78A8"
COLOR_ACCENT = "#E45756"
COLOR_SUB = "#F58518"
COLOR_LIGHT = "#B7C4D8"

RGB_PRIMARY = RGBColor(0x4C, 0x78, 0xA8)
RGB_ACCENT = RGBColor(0xE4, 0x57, 0x56)
RGB_DARK = RGBColor(0x1F, 0x2A, 0x37)
RGB_GRAY = RGBColor(0x6B, 0x72, 0x80)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

# matplotlib の日本語フォント
sns.set_theme(style="whitegrid", font=JP_FONT)
matplotlib.rcParams["font.family"] = JP_FONT
matplotlib.rcParams["axes.unicode_minus"] = False

# Plotly の日本語フォント
pio.templates["rental"] = go.layout.Template(
    layout=dict(font=dict(family=f"{JP_FONT}, sans-serif", size=15))
)
pio.templates.default = "plotly_white+rental"

# 画像の出力サイズ
IMG_WIDTH = 1400
IMG_HEIGHT = 780


# ------------------------------------------------------------------
# 画像保存のヘルパー
# ------------------------------------------------------------------

def save_plotly(fig, name):
    # Plotly の図を PNG にする (内部で Chrome を使う)
    #
    # タイトルと凡例が重ならないよう、上部に余白を広めに取り、
    # タイトルを一番上、凡例をその下(グラフ領域のすぐ上)に固定する。
    path = IMAGE_DIR / f"{name}.png"
    fig.update_layout(
        margin=dict(l=80, r=50, t=130, b=70),
        title=dict(x=0.01, xanchor="left", y=0.97, yanchor="top", font=dict(size=24)),
        legend=dict(orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom"),
    )
    fig.write_image(str(path), width=IMG_WIDTH, height=IMG_HEIGHT, scale=2)
    print(f"  保存: {path.name}")
    return path


def save_matplotlib(fig, name):
    # matplotlib の図を PNG にする
    path = IMAGE_DIR / f"{name}.png"
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  保存: {path.name}")
    return path


# ------------------------------------------------------------------
# 1. データ準備
# ------------------------------------------------------------------

print("[1/3] データを読み込みます")

raw = pd.read_excel(DATA_PATH, sheet_name="レンタル契約データ")

contracts = raw.groupby("契約ID", as_index=False).agg(
    契約日=("契約日", "first"),
    顧客区分=("顧客区分", "first"),
    顧客名=("顧客名", "first"),
    地域=("地域", "first"),
    契約月数=("レンタル期間(月)", "first"),
    ステータス=("ステータス", "first"),
    配送料=("配送料", "sum"),
    明細計合計=("明細計", "sum"),
    総数量=("数量", "sum"),
)
contracts["契約売上"] = contracts["明細計合計"] + contracts["配送料"]

details = raw[["明細ID", "契約ID", "商品カテゴリ", "商品名", "数量", "月額単価", "取付費単価", "明細計"]]
details = details.merge(
    contracts[["契約ID", "契約日", "顧客区分", "顧客名", "地域", "契約月数", "ステータス"]],
    on="契約ID",
    how="left",
)


def to_fiscal_year(d):
    if d.month >= 4:
        return d.year
    return d.year - 1


contracts["年度"] = contracts["契約日"].apply(to_fiscal_year)
contracts["年度ラベル"] = "FY" + contracts["年度"].astype(str)

# 月額合計と初期費用に分解する
details_tmp = details.copy()
details_tmp["月額小計"] = details_tmp["数量"] * details_tmp["月額単価"]
月額 = details_tmp.groupby("契約ID", as_index=False)["月額小計"].sum()
月額 = 月額.rename(columns={"月額小計": "月額合計"})

details_tmp["取付小計"] = details_tmp["数量"] * details_tmp["取付費単価"]
取付 = details_tmp.groupby("契約ID", as_index=False)["取付小計"].sum()
取付 = 取付.rename(columns={"取付小計": "取付費合計"})

contracts = contracts.merge(月額, on="契約ID", how="left")
contracts = contracts.merge(取付, on="契約ID", how="left")
contracts["初期費用"] = contracts["取付費合計"] + contracts["配送料"]

# 月ごとに展開する (按分)
展開 = contracts.loc[contracts.index.repeat(contracts["契約月数"])].copy()
展開["経過月"] = 展開.groupby("契約ID").cumcount()
展開["計上月"] = 展開["契約日"].dt.to_period("M") + 展開["経過月"]
展開["初期費用計上"] = 0
展開.loc[展開["経過月"] == 0, "初期費用計上"] = 展開.loc[展開["経過月"] == 0, "初期費用"]
展開["認識売上"] = 展開["月額合計"] + 展開["初期費用計上"]

期間終わり = pd.Timestamp("2026-03-01")

# 検算 (レポートに載せる数字が壊れていないことを確認)
総売上 = int(contracts["契約売上"].sum())
assert 総売上 == 2_009_825_000, f"総売上が想定と違います: {総売上:,}"
assert int(展開["認識売上"].sum()) == 総売上, "按分の合計が一致しません"
print(f"  検算OK 総売上 {総売上:,} 円 / 按分 {len(展開):,} 行")


# ------------------------------------------------------------------
# 2. グラフを作って画像にする
# ------------------------------------------------------------------

print("[2/3] グラフを画像にします")

images = {}

# --- 粒度トラップ ---
a_wrong = raw["契約金額合計"].sum()
c_facts = raw["明細計"].sum() + raw["配送料"].sum()

fig, ax = plt.subplots(figsize=(11, 6))
labels = ["誤\n明細行のまま合計", "正\n明細計 + 配送料"]
vals = [a_wrong, c_facts]
bars = ax.bar(labels, [v / 1e8 for v in vals], color=[COLOR_ACCENT, COLOR_PRIMARY], width=0.5)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v/1e8:,.1f}億円",
            ha="center", va="bottom", fontsize=18, fontweight="bold")
ax.set_ylabel("総額 (億円)", fontsize=13)
ax.set_title(f"集計粒度を誤ると {a_wrong/c_facts:.2f}倍 に膨らむ", fontsize=16)
ax.set_ylim(0, a_wrong / 1e8 * 1.18)
images["粒度"] = save_matplotlib(fig, "01_粒度トラップ")

# --- 月次売上 契約ベース vs 按分ベース ---
月次_契約 = contracts.copy()
月次_契約["年月"] = 月次_契約["契約日"].dt.to_period("M")
月次_契約 = 月次_契約.groupby("年月", as_index=False)["契約売上"].sum()
月次_契約["年月"] = 月次_契約["年月"].dt.to_timestamp()

月次_按分 = 展開.groupby("計上月", as_index=False)["認識売上"].sum()
月次_按分["計上月"] = 月次_按分["計上月"].dt.to_timestamp()
月次_按分_窓 = 月次_按分[月次_按分["計上月"] <= 期間終わり]

fig = go.Figure()
fig.add_bar(x=月次_契約["年月"], y=月次_契約["契約売上"], name="契約ベース(受注高)",
            marker_color=COLOR_LIGHT)
fig.add_scatter(x=月次_按分_窓["計上月"], y=月次_按分_窓["認識売上"], name="按分ベース(認識売上)",
                mode="lines+markers", line=dict(color=COLOR_ACCENT, width=4))
fig.update_layout(title="月次売上 — 契約ベース vs 按分ベース", yaxis_title="売上 (円)",
                  hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0))
images["月次売上"] = save_plotly(fig, "02_月次売上_2軸")

# --- 認識売上の内訳 ---
内訳 = 展開.groupby("計上月", as_index=False)[["月額合計", "初期費用計上"]].sum()
内訳["計上月"] = 内訳["計上月"].dt.to_timestamp()
内訳 = 内訳[内訳["計上月"] <= 期間終わり]

fig = go.Figure()
fig.add_bar(x=内訳["計上月"], y=内訳["月額合計"], name="月額 (継続収益)", marker_color=COLOR_PRIMARY)
fig.add_bar(x=内訳["計上月"], y=内訳["初期費用計上"], name="初期費用 (取付+配送)", marker_color=COLOR_SUB)
fig.update_layout(barmode="stack", title="認識売上の内訳 — 継続収益 と 初期費用",
                  yaxis_title="売上 (円)", legend=dict(orientation="h", y=1.12, x=0))
images["内訳"] = save_plotly(fig, "03_収益構造")

合計_月額 = int(内訳["月額合計"].sum())
合計_初期 = int(内訳["初期費用計上"].sum())
継続比率 = 合計_月額 / (合計_月額 + 合計_初期)

# --- 年度比較 ---
年度別 = contracts.groupby("年度ラベル", as_index=False).agg(
    契約数=("契約ID", "count"),
    売上=("契約売上", "sum"),
    平均契約額=("契約売上", "mean"),
    顧客数=("顧客名", "nunique"),
)

fig, axes = plt.subplots(1, 4, figsize=(18, 4.5))
for ax, 指標名 in zip(axes, ["契約数", "売上", "平均契約額", "顧客数"]):
    値 = 年度別[指標名].values
    ax.bar(年度別["年度ラベル"], 値, color=[COLOR_LIGHT, COLOR_PRIMARY], width=0.5)
    伸び率 = (値[1] - 値[0]) / 値[0] * 100
    ax.set_title(f"{指標名}\n前年比 {伸び率:+.1f}%", fontsize=14)
    for i, v in enumerate(値):
        ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom", fontsize=11)
plt.tight_layout()
images["年度"] = save_matplotlib(fig, "04_年度比較")

売上伸び率 = (年度別["売上"].values[1] - 年度別["売上"].values[0]) / 年度別["売上"].values[0] * 100

# --- 年度別 月次推移 ---
月次_契約2 = 月次_契約.copy()
月次_契約2["月"] = 月次_契約2["年月"].dt.month
月次_契約2["年度"] = 月次_契約2["年月"].apply(to_fiscal_year)
ピボット = 月次_契約2.pivot_table(index="月", columns="年度", values="契約売上")
ピボット = ピボット.reindex([4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3])

fig = go.Figure()
for 年度 in ピボット.columns:
    fig.add_scatter(x=[f"{m}月" for m in ピボット.index], y=ピボット[年度],
                    name=f"FY{年度}", mode="lines+markers", line=dict(width=4))
fig.update_layout(title="年度別 月次売上の推移 (4月始まり)", yaxis_title="売上 (円)",
                  hovermode="x unified")
images["YoY"] = save_plotly(fig, "05_年度別推移")

# --- ABC分析 ---
商品別 = details.groupby(["商品カテゴリ", "商品名"], as_index=False).agg(
    売上=("明細計", "sum"), 数量=("数量", "sum"), 明細数=("明細ID", "count"),
)
商品別 = 商品別.sort_values("売上", ascending=False).reset_index(drop=True)
商品別["構成比"] = 商品別["売上"] / 商品別["売上"].sum()
商品別["累積構成比"] = 商品別["構成比"].cumsum()


def abc_rank(累積):
    if 累積 <= 0.80:
        return "A"
    if 累積 <= 0.95:
        return "B"
    return "C"


商品別["ランク"] = 商品別["累積構成比"].apply(abc_rank)

色 = {"A": COLOR_ACCENT, "B": COLOR_SUB, "C": COLOR_LIGHT}
fig = go.Figure()
fig.add_bar(x=商品別["商品名"], y=商品別["売上"], name="売上",
            marker_color=[色[r] for r in 商品別["ランク"]])
fig.add_scatter(x=商品別["商品名"], y=商品別["累積構成比"] * 100, name="累積構成比(%)",
                yaxis="y2", mode="lines+markers", line=dict(color="#333333", width=3))
fig.add_hline(y=80, line_dash="dash", line_color="gray", yref="y2")
fig.update_layout(title="商品別 ABC分析 — 赤=A 橙=B 灰=C", yaxis=dict(title="売上 (円)"),
                  yaxis2=dict(title="累積構成比 (%)", overlaying="y", side="right",
                              range=[0, 105], showgrid=False),
                  xaxis_tickangle=-45)
images["ABC"] = save_plotly(fig, "06_ABC分析")

Aランク数 = int((商品別["ランク"] == "A").sum())
Aランク比率 = 商品別.loc[商品別["ランク"] == "A", "売上"].sum() / 商品別["売上"].sum()

# --- カテゴリ別 ---
カテゴリ別 = details.groupby("商品カテゴリ", as_index=False).agg(
    売上=("明細計", "sum"), 明細数=("明細ID", "count"),
)

fig = px.pie(カテゴリ別, values="売上", names="商品カテゴリ", hole=0.45,
             title="カテゴリ別 売上構成", color_discrete_sequence=px.colors.qualitative.Set2)
images["カテゴリ"] = save_plotly(fig, "07_カテゴリ構成")

# 件数と金額の対比 (機材の逆転)
fig, ax = plt.subplots(figsize=(11, 5.5))
x = range(len(カテゴリ別))
幅 = 0.38
件数比 = カテゴリ別["明細数"] / カテゴリ別["明細数"].sum() * 100
金額比 = カテゴリ別["売上"] / カテゴリ別["売上"].sum() * 100
ax.bar([i - 幅 / 2 for i in x], 件数比, 幅, label="明細数の割合", color=COLOR_LIGHT)
ax.bar([i + 幅 / 2 for i in x], 金額比, 幅, label="売上の割合", color=COLOR_ACCENT)
ax.set_xticks(list(x))
ax.set_xticklabels(カテゴリ別["商品カテゴリ"], fontsize=13)
ax.set_ylabel("構成比 (%)", fontsize=12)
ax.set_title("件数と金額で順位が逆転する — 機材は明細14%で売上46%", fontsize=15)
ax.legend(fontsize=11)
for i, (c, m) in enumerate(zip(件数比, 金額比)):
    ax.text(i - 幅 / 2, c, f"{c:.1f}%", ha="center", va="bottom", fontsize=11)
    ax.text(i + 幅 / 2, m, f"{m:.1f}%", ha="center", va="bottom", fontsize=11, fontweight="bold")
plt.tight_layout()
images["逆転"] = save_matplotlib(fig, "08_件数と金額の逆転")

# --- 顧客分析 ---
顧客別 = contracts.groupby(["顧客区分", "顧客名"], as_index=False).agg(
    契約数=("契約ID", "count"), 売上合計=("契約売上", "sum"),
)
顧客別 = 顧客別.sort_values("売上合計", ascending=False).reset_index(drop=True)

区分別 = 顧客別.groupby("顧客区分", as_index=False).agg(
    顧客数=("顧客名", "count"), 売上=("売上合計", "sum"), 平均LTV=("売上合計", "mean"),
)

fig = px.bar(顧客別.groupby("顧客区分", as_index=False)["売上合計"].sum(),
             x="顧客区分", y="売上合計", color="顧客区分", title="顧客区分別 売上",
             color_discrete_sequence=[COLOR_PRIMARY, COLOR_SUB])
fig.update_layout(yaxis_title="売上 (円)", showlegend=False)
images["顧客区分"] = save_plotly(fig, "09_顧客区分別売上")

顧客別2 = 顧客別.copy()
顧客別2["累積構成比"] = 顧客別2["売上合計"].cumsum() / 顧客別2["売上合計"].sum()
顧客別2["顧客割合"] = range(1, len(顧客別2) + 1)
顧客別2["顧客割合"] = 顧客別2["顧客割合"] / len(顧客別2)

fig = go.Figure()
fig.add_scatter(x=顧客別2["顧客割合"] * 100, y=顧客別2["累積構成比"] * 100, mode="lines",
                line=dict(color=COLOR_PRIMARY, width=4), name="実際の分布")
fig.add_scatter(x=[0, 100], y=[0, 100], mode="lines",
                line=dict(color="gray", dash="dash"), name="完全に均等な場合")
fig.update_layout(title="顧客の売上集中度", xaxis_title="顧客の割合 (%)",
                  yaxis_title="売上の累積構成比 (%)")
images["集中度"] = save_plotly(fig, "10_売上集中度")

上位10比率 = 顧客別.head(10)["売上合計"].sum() / 顧客別["売上合計"].sum()

# --- 地域別 ---
地域別 = contracts.groupby("地域", as_index=False).agg(売上=("契約売上", "sum"))
地域別 = 地域別.sort_values("売上", ascending=False)
fig = px.bar(地域別, x="地域", y="売上", color="売上", title="地域別 売上",
             color_continuous_scale="Blues")
fig.update_layout(yaxis_title="売上 (円)", coloraxis_showscale=False)
images["地域"] = save_plotly(fig, "11_地域別売上")

# --- 延長率 ---
延長 = contracts.copy()
延長["延長したか"] = (延長["ステータス"] == "延長").astype(int)
月数別延長 = 延長.groupby("契約月数", as_index=False).agg(
    契約数=("契約ID", "count"), 延長数=("延長したか", "sum"),
)
月数別延長["延長率"] = 月数別延長["延長数"] / 月数別延長["契約数"]

fig = go.Figure()
fig.add_bar(x=月数別延長["契約月数"].astype(str) + "ヶ月", y=月数別延長["延長率"] * 100,
            marker_color=COLOR_PRIMARY)
fig.update_layout(title="契約期間別 延長率 — 期間が長いほど延長されない",
                  yaxis_title="延長率 (%)")
images["延長率"] = save_plotly(fig, "12_契約期間別延長率")

# --- 稼働台数 ---
稼働 = 展開.groupby("計上月", as_index=False).agg(
    稼働台数=("総数量", "sum"), 稼働契約数=("契約ID", "count"),
)
稼働["計上月"] = 稼働["計上月"].dt.to_timestamp()
稼働 = 稼働[稼働["計上月"] <= 期間終わり]

fig = go.Figure()
fig.add_scatter(x=稼働["計上月"], y=稼働["稼働台数"], name="稼働台数", mode="lines",
                fill="tozeroy", line=dict(color=COLOR_PRIMARY, width=3))
fig.add_scatter(x=稼働["計上月"], y=稼働["稼働契約数"], name="稼働契約数", mode="lines",
                yaxis="y2", line=dict(color=COLOR_ACCENT, width=3))
fig.update_layout(title="月次 稼働台数と稼働契約数", yaxis=dict(title="稼働台数"),
                  yaxis2=dict(title="稼働契約数", overlaying="y", side="right", showgrid=False),
                  hovermode="x unified", legend=dict(orientation="h", y=1.12, x=0))
images["稼働"] = save_plotly(fig, "13_稼働台数")

明細展開 = details.loc[details.index.repeat(details["契約月数"])].copy()
明細展開["経過月"] = 明細展開.groupby("明細ID").cumcount()
明細展開["計上月"] = 明細展開["契約日"].dt.to_period("M") + 明細展開["経過月"]
カテゴリ稼働 = 明細展開.groupby(["計上月", "商品カテゴリ"], as_index=False)["数量"].sum()
カテゴリ稼働["計上月"] = カテゴリ稼働["計上月"].dt.to_timestamp()
カテゴリ稼働 = カテゴリ稼働[カテゴリ稼働["計上月"] <= 期間終わり]

fig = px.area(カテゴリ稼働, x="計上月", y="数量", color="商品カテゴリ",
              title="カテゴリ別 稼働台数の推移",
              color_discrete_sequence=px.colors.qualitative.Set2)
fig.update_layout(yaxis_title="稼働台数")
images["カテゴリ稼働"] = save_plotly(fig, "14_カテゴリ別稼働")


# ------------------------------------------------------------------
# 3. PowerPoint を組み立てる
# ------------------------------------------------------------------

print("[3/3] PowerPoint を組み立てます")

prs = Presentation()
prs.slide_width = Inches(13.333)   # 16:9
prs.slide_height = Inches(7.5)

BLANK = prs.slide_layouts[6]


def add_textbox(slide, left, top, width, height, text, size=18,
                bold=False, color=RGB_DARK, align_center=False):
    # テキストボックスを1つ置く
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = line
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
        p.font.name = JP_FONT
        if align_center:
            from pptx.enum.text import PP_ALIGN
            p.alignment = PP_ALIGN.CENTER
    return box


def add_band(slide, top, height, color):
    # 背景の帯を置く
    from pptx.enum.shapes import MSO_SHAPE
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(top), prs.slide_width, Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_section_title(slide, title):
    # 各スライド上部の見出し
    add_band(slide, 0, 0.95, RGB_PRIMARY)
    add_textbox(slide, 0.55, 0.2, 12.2, 0.6, title, size=26, bold=True, color=RGB_WHITE)


def add_chart_slide(title, image_path, bullets):
    # 左にグラフ、右に要点
    slide = prs.slides.add_slide(BLANK)
    add_section_title(slide, title)
    slide.shapes.add_picture(str(image_path), Inches(0.4), Inches(1.35), width=Inches(8.6))
    text = "\n\n".join(f"■ {b}" for b in bullets)
    add_textbox(slide, 9.3, 1.5, 3.6, 5.4, text, size=14)
    return slide


def add_kpi_slide(title, kpis, note):
    # 数字を大きく並べるスライド
    slide = prs.slides.add_slide(BLANK)
    add_section_title(slide, title)
    幅 = 12.4 / len(kpis)
    for i, (ラベル, 値, 補足) in enumerate(kpis):
        左 = 0.45 + i * 幅
        add_textbox(slide, 左, 1.9, 幅 - 0.2, 0.5, ラベル, size=15, color=RGB_GRAY,
                    align_center=True)
        add_textbox(slide, 左, 2.5, 幅 - 0.2, 1.2, 値, size=40, bold=True,
                    color=RGB_PRIMARY, align_center=True)
        add_textbox(slide, 左, 3.9, 幅 - 0.2, 0.8, 補足, size=13, color=RGB_GRAY,
                    align_center=True)
    add_textbox(slide, 0.55, 5.3, 12.2, 1.6, note, size=16)
    return slide


def add_text_slide(title, bullets):
    slide = prs.slides.add_slide(BLANK)
    add_section_title(slide, title)
    text = "\n\n".join(f"■ {b}" for b in bullets)
    add_textbox(slide, 0.7, 1.6, 11.9, 5.3, text, size=18)
    return slide


# --- 表紙 ---
slide = prs.slides.add_slide(BLANK)
add_band(slide, 0, 7.5, RGB_PRIMARY)
add_textbox(slide, 1.0, 2.4, 11.3, 1.2, "レンタル売上データ 分析レポート",
            size=44, bold=True, color=RGB_WHITE)
add_textbox(slide, 1.0, 3.7, 11.3, 0.6, "FY2024 - FY2025 (2024年4月 〜 2026年3月)",
            size=20, color=RGB_WHITE)
add_textbox(slide, 1.0, 4.5, 11.3, 1.2,
            "契約 8,182件 / 明細 26,531件 / 顧客 325件 / 商品 22種",
            size=16, color=RGB_WHITE)

# --- サマリー ---
add_kpi_slide(
    "エグゼクティブサマリー",
    [
        ("総売上 (2年分)", f"{総売上/1e8:.1f}億円", "明細計 + 配送料"),
        ("前年比", f"+{売上伸び率:.1f}%", "FY2024 → FY2025"),
        ("継続収益比率", f"{継続比率:.1%}", "ストック型の事業構造"),
        ("上位10顧客", f"{上位10比率:.1%}", "売上に占める割合"),
    ],
    "本レポートは2年分のレンタル契約データを分析したもの。\n"
    "売上は堅調に成長しており、収益の約9割が継続課金による。一方で少数の法人顧客への依存度が高い。",
)

# --- データ概要 ---
add_text_slide(
    "分析データの概要",
    [
        "対象期間: 2024年4月1日 〜 2026年3月31日 (日本の年度でちょうど2年分)",
        "データ量: 契約 8,182件 / 明細 26,531件 / 顧客 325件 / 商品 22種 / 地域 10都道府県",
        "商品カテゴリ: 家具・家電・機材の3種。機材は法人のみ、個人は家具・家電のみという構造",
        "契約期間: 1・3・6・12・24・36ヶ月の6水準。最多は12ヶ月",
        "データ品質: 欠損は配送料列のみ (これは仕様)。商品マスタとの整合率は100%",
    ],
)

# --- 粒度トラップ ---
add_chart_slide(
    "【前提】売上の算出方法を確定させる",
    images["粒度"],
    [
        "元データの「契約金額合計」列は契約単位の値が全明細行にコピーされた派生列",
        f"そのまま合計すると {a_wrong/1e8:.1f}億円 となり、実際の {c_facts/1e8:.1f}億円 の"
        f"{a_wrong/c_facts:.2f}倍 に膨らむ",
        "本レポートの売上はすべて「明細計 + 配送料」で算出している",
        "金額式は検算済み (一致率100%)",
    ],
)

# --- 月次売上 ---
add_chart_slide(
    "売上には2つの見方がある",
    images["月次売上"],
    [
        "契約ベース: 契約日に契約総額を全額計上。営業の受注成果を表す",
        "按分ベース: 契約期間の各月に月額を配分。事業の収益実態を表す",
        "契約ベースは3月に大きな山ができるが、これは長期契約の総額が契約月に集中するため",
        "按分ベースで見ると、収益は着実に右肩上がりで積み上がっている",
    ],
)

# --- 収益構造 ---
add_chart_slide(
    "収益構造 — ストック型ビジネス",
    images["内訳"],
    [
        f"月額 (継続収益): {合計_月額/1e8:.2f}億円 ({継続比率:.1%})",
        f"初期費用 (取付+配送): {合計_初期/1e8:.2f}億円 ({1-継続比率:.1%})",
        "売上の約9割が毎月積み上がる継続収益",
        "既存契約が積み上がることで、新規受注がなくても一定の収益が見込める構造",
    ],
)

# --- 年度比較 ---
add_chart_slide(
    "年度比較 — FY2025は売上34%成長",
    images["年度"],
    [
        f"売上 {売上伸び率:+.1f}% と大きく伸長",
        "契約数 +21.9%、平均契約額 +10.2%",
        "件数と単価の両方が伸びており、成長の質が良い",
        "顧客数はほぼ横ばい。既存顧客の取引拡大が成長の主因",
    ],
)

add_chart_slide(
    "季節性 — 3月と9月に需要が集中",
    images["YoY"],
    [
        "3月が突出、9月が第二の山",
        "年度末の予算消化と、下期開始のタイミングによる法人需要",
        "季節変動が大きいため、前月比ではなく前年同月比で評価すべき",
        "FY2025は全月でFY2024を上回っている",
    ],
)

# --- 商品分析 ---
add_chart_slide(
    "商品分析 — ABC分析",
    images["ABC"],
    [
        f"上位{Aランク数}商品 (全22商品の半数) で売上の{Aランク比率:.1%}を占める",
        "Aランク商品は在庫確保と調達の優先度が高い",
        "Cランクは4商品。取扱継続の要否を検討する余地がある",
        "測量機・監視カメラなど高単価の機材が上位を占める",
    ],
)

add_chart_slide(
    "商品分析 — 件数と金額で順位が逆転する",
    images["逆転"],
    [
        "機材は明細数では13.8%だが、売上では46.2%を占める",
        "測量機 (月額8,000〜20,000円) など高単価商品が含まれるため",
        "家具・家電は件数が多いが単価が低い",
        "件数ベースの指標だけを見ると、収益の実態を見誤る",
    ],
)

add_chart_slide(
    "カテゴリ別 売上構成",
    images["カテゴリ"],
    [
        "機材が売上の最大セグメント",
        "機材は法人専用、個人は家具・家電のみという明確な構造",
        "顧客区分によって取扱商材が完全に分かれている",
        "セグメント別の施策設計が必要",
    ],
)

# --- 顧客分析 ---
add_chart_slide(
    "顧客分析 — 法人18社が売上の79%",
    images["顧客区分"],
    [
        "個人: 307名 / 売上 4.2億円 (21%) / 平均LTV 137万円",
        "法人: 18社 / 売上 15.9億円 (79%) / 平均LTV 8,825万円",
        "法人のLTVは個人の約64倍",
        "顧客数では個人が94%を占めるが、売上構成は正反対",
    ],
)

add_chart_slide(
    "顧客分析 — 売上の集中度が高い",
    images["集中度"],
    [
        f"上位10顧客 (全体の3.1%) で売上の{上位10比率:.1%}",
        "上位20顧客で80.9%、上位50顧客で89.3%",
        "少数の大口顧客に強く依存した収益構造",
        "主要顧客の離反は事業インパクトが大きい。関係維持が最重要課題",
    ],
)

add_chart_slide(
    "地域別 売上",
    images["地域"],
    [
        "東京都が最大。首都圏 (東京・神奈川・埼玉・千葉) で大半を占める",
        "大阪・愛知・福岡が続く",
        "地方は件数・金額ともに限定的",
        "エリア拡大の余地と、既存エリアの深耕のどちらを優先するか判断が必要",
    ],
)

# --- 稼働・継続 ---
add_chart_slide(
    "延長率 — 契約期間と逆相関",
    images["延長率"],
    [
        "1ヶ月契約は13.2%が延長、36ヶ月契約は0.0%",
        "短期で借りて必要に応じて延長する行動パターン",
        "顧客区分別では個人10.8%、法人3.5%",
        "短期契約は延長を前提とした価格設計・案内が有効",
    ],
)

add_chart_slide(
    "稼働台数の推移",
    images["稼働"],
    [
        "稼働台数・稼働契約数ともに一貫して増加",
        "契約が積み上がり、同時に稼働する台数が増えている",
        "在庫計画・調達計画の基礎指標となる",
        "今後の返却時期を踏まえた需給予測が必要",
    ],
)

add_chart_slide(
    "カテゴリ別 稼働台数",
    images["カテゴリ稼働"],
    [
        "家具・家電が台数ベースの大半を占める",
        "機材は台数こそ少ないが、売上への寄与は最大",
        "カテゴリごとに在庫回転の性格が異なる",
        "調達判断はカテゴリ別に分けて行うべき",
    ],
)

# --- まとめ ---
add_text_slide(
    "まとめと示唆",
    [
        f"【成長】FY2025は売上 {売上伸び率:+.1f}%。件数・単価がともに伸びており成長の質は良好",
        f"【構造】継続収益が{継続比率:.1%}を占めるストック型。既存契約の積み上げが収益を支える",
        f"【リスク】上位10顧客で売上の{上位10比率:.1%}。少数顧客への依存度が高く、離反の影響が大きい",
        "【機会】機材は明細数14%で売上46%。高単価カテゴリの拡販余地が大きい",
        "【施策】短期契約は延長率が高い。延長を前提とした案内フローの整備が有効",
        "【次の一手】主要顧客の維持・機材カテゴリの拡販・短期契約からの延長導線の3点を優先",
    ],
)

# --- 付録 ---
add_text_slide(
    "付録 — 分析の前提と検証",
    [
        "売上定義: 明細計 + 配送料。契約金額合計列は派生列のため使用していない",
        "金額式: 明細計 = 数量 × 月額単価 × 契約期間 + 数量 × 取付費単価 (一致率100%で検証済み)",
        "月次按分: 契約金額を契約期間の各月に配分。初月のみ初期費用を加算",
        "按分の検証: 展開後83,335行の合計が契約総額と1円の差もなく一致することを確認",
        "配送料は契約単位の費目のため、商品・カテゴリ別集計には含めていない",
        "データはダミーデータ。実在の企業・個人とは関係ありません",
    ],
)

prs.save(PPTX_PATH)
print()
print(f"完了: {PPTX_PATH}")
print(f"      スライド {len(prs.slides.__iter__.__self__._sldIdLst)} 枚 / 画像 {len(images)} 枚")
