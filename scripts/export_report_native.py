# -*- coding: utf-8 -*-
r"""
分析結果を PowerPoint レポートとして書き出す (ネイティブ図表版)。

画像を貼るのではなく PowerPoint 本来のグラフとして埋め込むため、
    - 生成が速い (Chrome を使わない)
    - 受け取った人が PowerPoint 上でグラフを編集できる
という利点がある。

将来 backend/app/services/report.py に移し、FastAPI のダウンロード
エンドポイントと CLI の両方から同じ関数を呼ぶ。

使い方:
    .\.venv\Scripts\python scripts\export_report_native.py
"""

import time
from pathlib import Path

import pandas as pd
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

# ------------------------------------------------------------------
# 設定
# ------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "レンタル売上データ.xlsx"
REPORT_DIR = PROJECT_ROOT / "docs" / "report"
PPTX_PATH = REPORT_DIR / "レンタル売上分析レポート_編集可能.pptx"

REPORT_DIR.mkdir(parents=True, exist_ok=True)

JP_FONT = "Meiryo"

RGB_PRIMARY = RGBColor(0x4C, 0x78, 0xA8)
RGB_ACCENT = RGBColor(0xE4, 0x57, 0x56)
RGB_SUB = RGBColor(0xF5, 0x85, 0x18)
RGB_LIGHT = RGBColor(0xB7, 0xC4, 0xD8)
RGB_GREEN = RGBColor(0x54, 0xA2, 0x4B)
RGB_DARK = RGBColor(0x1F, 0x2A, 0x37)
RGB_GRAY = RGBColor(0x6B, 0x72, 0x80)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

開始時刻 = time.perf_counter()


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

# 月額と初期費用に分解する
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

# 按分 (月ごとに展開)
展開 = contracts.loc[contracts.index.repeat(contracts["契約月数"])].copy()
展開["経過月"] = 展開.groupby("契約ID").cumcount()
展開["計上月"] = 展開["契約日"].dt.to_period("M") + 展開["経過月"]
展開["初期費用計上"] = 0
展開.loc[展開["経過月"] == 0, "初期費用計上"] = 展開.loc[展開["経過月"] == 0, "初期費用"]
展開["認識売上"] = 展開["月額合計"] + 展開["初期費用計上"]

期間終わり = pd.Timestamp("2026-03-01")

# 検算 (数字が壊れていたらレポートを作らずに止める)
総売上 = int(contracts["契約売上"].sum())
assert 総売上 == 2_009_825_000, f"総売上が想定と違います: {総売上:,}"
assert int(展開["認識売上"].sum()) == 総売上, "按分の合計が一致しません"
print(f"  検算OK 総売上 {総売上:,} 円")


# ------------------------------------------------------------------
# 2. 集計
# ------------------------------------------------------------------

print("[2/3] 集計します")

# 月次売上 (契約ベース / 按分ベース)
月次_契約 = contracts.copy()
月次_契約["年月"] = 月次_契約["契約日"].dt.to_period("M")
月次_契約 = 月次_契約.groupby("年月", as_index=False)["契約売上"].sum()

月次_按分 = 展開.groupby("計上月", as_index=False)["認識売上"].sum()
月次_按分 = 月次_按分[月次_按分["計上月"].dt.to_timestamp() <= 期間終わり]

月ラベル = [str(p) for p in 月次_契約["年月"]]

# 認識売上の内訳
内訳 = 展開.groupby("計上月", as_index=False)[["月額合計", "初期費用計上"]].sum()
内訳 = 内訳[内訳["計上月"].dt.to_timestamp() <= 期間終わり]
合計_月額 = int(内訳["月額合計"].sum())
合計_初期 = int(内訳["初期費用計上"].sum())
継続比率 = 合計_月額 / (合計_月額 + 合計_初期)

# 年度別
年度別 = contracts.groupby("年度ラベル", as_index=False).agg(
    契約数=("契約ID", "count"),
    売上=("契約売上", "sum"),
    平均契約額=("契約売上", "mean"),
    顧客数=("顧客名", "nunique"),
)
売上伸び率 = (年度別["売上"].values[1] - 年度別["売上"].values[0]) / 年度別["売上"].values[0] * 100
契約数伸び率 = (年度別["契約数"].values[1] - 年度別["契約数"].values[0]) / 年度別["契約数"].values[0] * 100
単価伸び率 = (年度別["平均契約額"].values[1] - 年度別["平均契約額"].values[0]) / 年度別["平均契約額"].values[0] * 100

# 年度別の月次推移
月次_契約2 = 月次_契約.copy()
月次_契約2["月"] = 月次_契約2["年月"].dt.month
月次_契約2["年度"] = 月次_契約2["年月"].dt.to_timestamp().apply(to_fiscal_year)
ピボット = 月次_契約2.pivot_table(index="月", columns="年度", values="契約売上")
月順 = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]
ピボット = ピボット.reindex(月順)

# 商品別 ABC
商品別 = details.groupby("商品名", as_index=False).agg(
    売上=("明細計", "sum"), 明細数=("明細ID", "count"),
)
商品別 = 商品別.sort_values("売上", ascending=False).reset_index(drop=True)
商品別["累積構成比"] = 商品別["売上"].cumsum() / 商品別["売上"].sum()


def abc_rank(累積):
    if 累積 <= 0.80:
        return "A"
    if 累積 <= 0.95:
        return "B"
    return "C"


商品別["ランク"] = 商品別["累積構成比"].apply(abc_rank)
Aランク数 = int((商品別["ランク"] == "A").sum())
Aランク比率 = 商品別.loc[商品別["ランク"] == "A", "売上"].sum() / 商品別["売上"].sum()

# カテゴリ別
カテゴリ別 = details.groupby("商品カテゴリ", as_index=False).agg(
    売上=("明細計", "sum"), 明細数=("明細ID", "count"),
)
カテゴリ別["件数比"] = カテゴリ別["明細数"] / カテゴリ別["明細数"].sum() * 100
カテゴリ別["金額比"] = カテゴリ別["売上"] / カテゴリ別["売上"].sum() * 100

# 顧客別
顧客別 = contracts.groupby(["顧客区分", "顧客名"], as_index=False).agg(
    契約数=("契約ID", "count"), 売上合計=("契約売上", "sum"),
)
顧客別 = 顧客別.sort_values("売上合計", ascending=False).reset_index(drop=True)

区分別 = 顧客別.groupby("顧客区分", as_index=False).agg(
    顧客数=("顧客名", "count"), 売上=("売上合計", "sum"), 平均LTV=("売上合計", "mean"),
)
上位10比率 = 顧客別.head(10)["売上合計"].sum() / 顧客別["売上合計"].sum()

# 集中度カーブ (325点は多すぎるので間引く)
集中度 = 顧客別.copy()
集中度["累積構成比"] = 集中度["売上合計"].cumsum() / 集中度["売上合計"].sum() * 100
集中度["顧客割合"] = (集中度.index + 1) / len(集中度) * 100
集中度 = 集中度.iloc[::8]  # 8件ごとに間引く

# 地域別
地域別 = contracts.groupby("地域", as_index=False).agg(売上=("契約売上", "sum"))
地域別 = 地域別.sort_values("売上", ascending=False)

# 延長率
延長 = contracts.copy()
延長["延長したか"] = (延長["ステータス"] == "延長").astype(int)
月数別延長 = 延長.groupby("契約月数", as_index=False).agg(
    契約数=("契約ID", "count"), 延長数=("延長したか", "sum"),
)
月数別延長["延長率"] = 月数別延長["延長数"] / 月数別延長["契約数"] * 100

# 打ち切り (契約中) を除いた延長率も出す。
# 契約期間が長いほど「まだ終わっていない」契約が多く、そのままだと延長率が低く見えるため。
母集団 = 延長[延長["ステータス"].isin(["返却済", "延長"])]
母集団別 = 母集団.groupby("契約月数", as_index=False).agg(
    母集団数=("契約ID", "count"), 母集団延長数=("延長したか", "sum"),
)
月数別延長 = 月数別延長.merge(母集団別, on="契約月数", how="left")
月数別延長["母集団数"] = 月数別延長["母集団数"].fillna(0)
# 母集団が0件 (36ヶ月) は「0%」ではなく「該当なし」。NaN のままにする
月数別延長["延長率_母集団"] = 月数別延長["母集団延長数"] / 月数別延長["母集団数"] * 100

契約中件数 = 延長[延長["ステータス"] == "契約中"].groupby("契約月数").size()

# 稼働台数
稼働 = 展開.groupby("計上月", as_index=False).agg(
    稼働台数=("総数量", "sum"), 稼働契約数=("契約ID", "count"),
)
稼働 = 稼働[稼働["計上月"].dt.to_timestamp() <= 期間終わり]

# カテゴリ別 稼働台数
明細展開 = details.loc[details.index.repeat(details["契約月数"])].copy()
明細展開["経過月"] = 明細展開.groupby("明細ID").cumcount()
明細展開["計上月"] = 明細展開["契約日"].dt.to_period("M") + 明細展開["経過月"]
カテゴリ稼働 = 明細展開.groupby(["計上月", "商品カテゴリ"], as_index=False)["数量"].sum()
カテゴリ稼働 = カテゴリ稼働[カテゴリ稼働["計上月"].dt.to_timestamp() <= 期間終わり]
カテゴリ稼働 = カテゴリ稼働.pivot(index="計上月", columns="商品カテゴリ", values="数量")
カテゴリ稼働 = カテゴリ稼働.fillna(0)


# ------------------------------------------------------------------
# 3. PowerPoint を組み立てる
# ------------------------------------------------------------------

print("[3/3] PowerPoint を組み立てます")

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]


def add_textbox(slide, left, top, width, height, text, size=18,
                bold=False, color=RGB_DARK, center=False):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True
    for i, line in enumerate(text.split("\n")):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = line
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
        p.font.name = JP_FONT
        if center:
            p.alignment = PP_ALIGN.CENTER
    return box


def add_band(slide, top, height, color):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(top), prs.slide_width, Inches(height)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def add_header(slide, title):
    add_band(slide, 0, 0.95, RGB_PRIMARY)
    add_textbox(slide, 0.55, 0.2, 12.2, 0.6, title, size=25, bold=True, color=RGB_WHITE)


def add_chart(slide, chart_type, categories, series, left, top, width, height,
              colors=None, number_format="#,##0", legend=True, point_colors=None):
    """PowerPoint のネイティブ図表を1つ置く。

    series      : {系列名: [値, ...]} の辞書
    colors      : 系列ごとの色 [RGBColor, ...]
    point_colors: 1系列のとき、棒ごとに色を変えるための [RGBColor, ...]
    """
    chart_data = CategoryChartData()
    chart_data.categories = categories
    for 系列名, 値 in series.items():
        chart_data.add_series(系列名, 値)

    frame = slide.shapes.add_chart(
        chart_type, Inches(left), Inches(top), Inches(width), Inches(height), chart_data
    )
    chart = frame.chart

    # フォント (日本語)
    chart.font.size = Pt(11)
    chart.font.name = JP_FONT

    # 凡例
    if legend and len(series) > 1:
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    else:
        chart.has_legend = False

    # 系列の色
    if colors:
        for i, s in enumerate(chart.plots[0].series):
            if i < len(colors):
                s.format.fill.solid()
                s.format.fill.fore_color.rgb = colors[i]

    # 棒ごとの色 (ABCランクの塗り分けなど)
    if point_colors:
        s = chart.plots[0].series[0]
        for i, 色 in enumerate(point_colors):
            point = s.points[i]
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = 色

    # 数値軸の書式
    if chart_type != XL_CHART_TYPE.DOUGHNUT:
        chart.value_axis.tick_labels.number_format = number_format
        chart.value_axis.tick_labels.number_format_is_linked = False
        chart.value_axis.has_major_gridlines = True

    return chart


def add_chart_slide(title, bullets):
    """左にグラフ、右に要点というレイアウトの土台を作る。"""
    slide = prs.slides.add_slide(BLANK)
    add_header(slide, title)
    text = "\n\n".join(f"■ {b}" for b in bullets)
    add_textbox(slide, 9.35, 1.5, 3.6, 5.4, text, size=13)
    return slide


def add_text_slide(title, bullets, size=17):
    slide = prs.slides.add_slide(BLANK)
    add_header(slide, title)
    text = "\n\n".join(f"■ {b}" for b in bullets)
    add_textbox(slide, 0.7, 1.6, 11.9, 5.3, text, size=size)
    return slide


# ===== 1. 表紙 =====
slide = prs.slides.add_slide(BLANK)
add_band(slide, 0, 7.5, RGB_PRIMARY)
add_textbox(slide, 1.0, 2.4, 11.3, 1.2, "レンタル売上データ 分析レポート",
            size=44, bold=True, color=RGB_WHITE)
add_textbox(slide, 1.0, 3.7, 11.3, 0.6, "FY2024 - FY2025 (2024年4月 〜 2026年3月)",
            size=20, color=RGB_WHITE)
add_textbox(slide, 1.0, 4.5, 11.3, 1.2,
            "契約 8,182件 / 明細 26,531件 / 顧客 325件 / 商品 22種",
            size=16, color=RGB_WHITE)

# ===== 2. サマリー =====
slide = prs.slides.add_slide(BLANK)
add_header(slide, "エグゼクティブサマリー")
kpis = [
    ("総売上 (2年分)", f"{総売上/1e8:.1f}億円", "明細計 + 配送料"),
    ("前年比", f"+{売上伸び率:.1f}%", "FY2024 → FY2025"),
    ("継続収益比率", f"{継続比率:.1%}", "ストック型の事業構造"),
    ("上位10顧客", f"{上位10比率:.1%}", "売上に占める割合"),
]
幅 = 12.4 / len(kpis)
for i, (ラベル, 値, 補足) in enumerate(kpis):
    左 = 0.45 + i * 幅
    add_textbox(slide, 左, 1.9, 幅 - 0.2, 0.5, ラベル, size=14, color=RGB_GRAY, center=True)
    add_textbox(slide, 左, 2.5, 幅 - 0.2, 1.2, 値, size=38, bold=True, color=RGB_PRIMARY, center=True)
    add_textbox(slide, 左, 3.9, 幅 - 0.2, 0.8, 補足, size=12, color=RGB_GRAY, center=True)
add_textbox(slide, 0.55, 5.2, 12.2, 1.8,
            "本レポートは2年分のレンタル契約データを分析したもの。\n"
            "売上は堅調に成長しており、収益の約9割が継続課金による。\n"
            "一方で少数の法人顧客への依存度が高い点はリスクとして認識が必要。", size=16)

# ===== 3. データ概要 =====
add_text_slide(
    "分析データの概要",
    [
        "対象期間: 2024年4月1日 〜 2026年3月31日 (日本の年度でちょうど2年分)",
        "データ量: 契約 8,182件 / 明細 26,531件 / 顧客 325件 / 商品 22種 / 地域 10都道府県",
        "商品カテゴリ: 家具・家電・機材の3種。機材は法人のみ、個人は家具・家電のみという構造",
        "契約期間: 1・3・6・12・24・36ヶ月の6水準。最多は12ヶ月",
        "データ品質: 欠損は配送料列のみ (仕様)。商品マスタとの整合率は100%",
    ],
)

# ===== 4. 売上の算出方法 =====
a_wrong = int(raw["契約金額合計"].sum())
slide = add_chart_slide(
    "【前提】売上の算出方法を確定させる",
    [
        "元データの「契約金額合計」列は、契約単位の値が全明細行にコピーされた派生列",
        f"そのまま合計すると {a_wrong/1e8:.1f}億円 となり、実際の {総売上/1e8:.1f}億円 の {a_wrong/総売上:.2f}倍 に膨らむ",
        "本レポートの売上はすべて「明細計 + 配送料」で算出",
        "金額式は一致率100%で検算済み",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          ["誤: 明細行のまま合計", "正: 明細計 + 配送料"],
          {"総額 (円)": [a_wrong, 総売上]},
          0.5, 1.4, 8.6, 5.6,
          point_colors=[RGB_ACCENT, RGB_PRIMARY], legend=False)

# ===== 5. 月次売上 =====
slide = add_chart_slide(
    "売上には2つの見方がある",
    [
        "契約ベース: 契約日に契約総額を全額計上。営業の受注成果",
        "按分ベース: 契約期間の各月に月額を配分。事業の収益実態",
        "契約ベースは3月に山ができるが、これは長期契約の総額が契約月に集中するため",
        "按分ベースで見ると収益は着実に積み上がっている",
    ],
)
add_chart(slide, XL_CHART_TYPE.LINE_MARKERS, 月ラベル,
          {
              "契約ベース (受注高)": list(月次_契約["契約売上"]),
              "按分ベース (認識売上)": list(月次_按分["認識売上"]),
          },
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_LIGHT, RGB_ACCENT])

# ===== 6. 収益構造 =====
slide = add_chart_slide(
    "収益構造 — ストック型ビジネス",
    [
        f"月額 (継続収益): {合計_月額/1e8:.2f}億円 ({継続比率:.1%})",
        f"初期費用 (取付+配送): {合計_初期/1e8:.2f}億円 ({1-継続比率:.1%})",
        "売上の約9割が毎月積み上がる継続収益",
        "既存契約の積み上げにより、新規受注がなくても一定の収益が見込める",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_STACKED,
          [str(p) for p in 内訳["計上月"]],
          {
              "月額 (継続収益)": list(内訳["月額合計"]),
              "初期費用 (取付+配送)": list(内訳["初期費用計上"]),
          },
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY, RGB_SUB])

# ===== 7. 年度比較 =====
slide = add_chart_slide(
    f"年度比較 — FY2025は売上 {売上伸び率:.0f}% 成長",
    [
        f"売上 {売上伸び率:+.1f}%",
        f"契約数 {契約数伸び率:+.1f}%",
        f"平均契約額 {単価伸び率:+.1f}%",
        "件数と単価の両方が伸びており、成長の質が良い",
        "顧客数はほぼ横ばい。既存顧客の取引拡大が成長の主因",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(年度別["年度ラベル"]),
          {"売上 (円)": list(年度別["売上"])},
          0.5, 1.4, 4.3, 5.6,
          point_colors=[RGB_LIGHT, RGB_PRIMARY], legend=False)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(年度別["年度ラベル"]),
          {"契約数 (件)": list(年度別["契約数"])},
          4.9, 1.4, 4.3, 5.6,
          point_colors=[RGB_LIGHT, RGB_SUB], legend=False)

# ===== 8. 季節性 =====
slide = add_chart_slide(
    "季節性 — 3月と9月に需要が集中",
    [
        "3月が突出、9月が第二の山",
        "年度末の予算消化と、下期開始のタイミングによる法人需要",
        "季節変動が大きいため、前月比ではなく前年同月比で評価すべき",
        "FY2025は全月でFY2024を上回っている",
    ],
)
add_chart(slide, XL_CHART_TYPE.LINE_MARKERS,
          [f"{m}月" for m in ピボット.index],
          {f"FY{年度}": list(ピボット[年度]) for 年度 in ピボット.columns},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_LIGHT, RGB_PRIMARY])

# ===== 9. ABC分析 =====
色マップ = {"A": RGB_ACCENT, "B": RGB_SUB, "C": RGB_LIGHT}
slide = add_chart_slide(
    "商品分析 — ABC分析 (赤=A 橙=B 灰=C)",
    [
        f"上位{Aランク数}商品 (全22商品の半数) で売上の{Aランク比率:.1%}を占める",
        "Aランク商品は在庫確保と調達の優先度が高い",
        "Cランクは4商品。取扱継続の要否を検討する余地がある",
        "測量機・監視カメラなど高単価の機材が上位を占める",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(商品別["商品名"]),
          {"売上 (円)": list(商品別["売上"])},
          0.5, 1.4, 8.6, 5.6,
          point_colors=[色マップ[r] for r in 商品別["ランク"]], legend=False)

# ===== 10. 累積構成比 (パレートの代替) =====
slide = add_chart_slide(
    "商品分析 — 累積構成比",
    [
        "売上の多い順に並べたときの累積構成比",
        f"{Aランク数}商品で80%に到達する",
        "上位への集中は中程度。極端な偏りではない",
        "複数商品でバランスよく売上を構成している",
    ],
)
add_chart(slide, XL_CHART_TYPE.LINE_MARKERS,
          list(商品別["商品名"]),
          {"累積構成比 (%)": [round(v * 100, 1) for v in 商品別["累積構成比"]]},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY], number_format="0", legend=False)

# ===== 11. 件数と金額の逆転 =====
slide = add_chart_slide(
    "商品分析 — 件数と金額で順位が逆転する",
    [
        "機材は明細数13.8%だが、売上では46.2%を占める",
        "測量機 (月額8,000〜20,000円) など高単価商品が含まれるため",
        "家具・家電は件数が多いが単価が低い",
        "件数ベースの指標だけを見ると収益の実態を見誤る",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(カテゴリ別["商品カテゴリ"]),
          {
              "明細数の割合 (%)": [round(v, 1) for v in カテゴリ別["件数比"]],
              "売上の割合 (%)": [round(v, 1) for v in カテゴリ別["金額比"]],
          },
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_LIGHT, RGB_ACCENT], number_format="0")

# ===== 12. カテゴリ構成 =====
slide = add_chart_slide(
    "カテゴリ別 売上構成",
    [
        "機材が売上の最大セグメント",
        "機材は法人専用、個人は家具・家電のみという明確な構造",
        "顧客区分によって取扱商材が完全に分かれている",
        "セグメント別の施策設計が必要",
    ],
)
chart = add_chart(slide, XL_CHART_TYPE.DOUGHNUT,
                  list(カテゴリ別["商品カテゴリ"]),
                  {"売上": list(カテゴリ別["売上"])},
                  0.5, 1.4, 8.6, 5.6, legend=False)
chart.has_legend = True
chart.legend.position = XL_LEGEND_POSITION.BOTTOM
chart.legend.include_in_layout = False

# ===== 13. 顧客区分 =====
slide = add_chart_slide(
    "顧客分析 — 法人18社が売上の79%",
    [
        f"個人: {int(区分別.loc[区分別['顧客区分']=='個人','顧客数'].iloc[0])}名 / "
        f"平均LTV {int(区分別.loc[区分別['顧客区分']=='個人','平均LTV'].iloc[0]):,}円",
        f"法人: {int(区分別.loc[区分別['顧客区分']=='法人','顧客数'].iloc[0])}社 / "
        f"平均LTV {int(区分別.loc[区分別['顧客区分']=='法人','平均LTV'].iloc[0]):,}円",
        "法人のLTVは個人の約64倍",
        "顧客数では個人が94%を占めるが、売上構成は正反対",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(区分別["顧客区分"]),
          {"売上 (円)": list(区分別["売上"])},
          0.5, 1.4, 8.6, 5.6,
          point_colors=[RGB_PRIMARY, RGB_SUB], legend=False)

# ===== 14. 集中度 =====
slide = add_chart_slide(
    "顧客分析 — 売上の集中度が高い",
    [
        f"上位10顧客 (全体の3.1%) で売上の{上位10比率:.1%}",
        "上位20顧客で80.9%、上位50顧客で89.3%",
        "少数の大口顧客に強く依存した収益構造",
        "主要顧客の離反は事業インパクトが大きく、関係維持が最重要課題",
    ],
)
add_chart(slide, XL_CHART_TYPE.LINE,
          [f"{v:.0f}%" for v in 集中度["顧客割合"]],
          {"売上の累積構成比 (%)": [round(v, 1) for v in 集中度["累積構成比"]]},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY], number_format="0", legend=False)

# ===== 15. 地域別 =====
slide = add_chart_slide(
    "地域別 売上",
    [
        "東京都が最大。首都圏 (東京・神奈川・埼玉・千葉) で大半を占める",
        "大阪・愛知・福岡が続く",
        "地方は件数・金額ともに限定的",
        "エリア拡大と既存エリアの深耕、どちらを優先するか判断が必要",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          list(地域別["地域"]),
          {"売上 (円)": list(地域別["売上"])},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY], legend=False)

# ===== 16. 延長率 =====
slide = add_chart_slide(
    "延長率 — 見かけの傾向に注意 (打ち切り)",
    [
        "全契約で見ると契約期間が長いほど延長率が低いように見える",
        "しかし36ヶ月契約は422件すべてが「契約中」= まだ1件も終わっていない",
        "延長率0%は「延長しなかった」ではなく「まだ分からない」",
        "返却済+延長のみで比較すると 11〜14% でほぼ横ばい。相関は消える",
        "契約期間別の延長率は必ず両方を並べて示す",
    ],
)
add_chart(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
          [f"{m}ヶ月" for m in 月数別延長["契約月数"]],
          {
              "全契約 (契約中を含む)": [round(v, 1) for v in 月数別延長["延長率"]],
              # 母集団0件のところは None にして棒を出さない (0% と誤読させないため)
              "返却済+延長のみ": [
                  None if pd.isna(v) else round(v, 1) for v in 月数別延長["延長率_母集団"]
              ],
          },
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_LIGHT, RGB_ACCENT], number_format="0.0")

# ===== 17. 稼働台数 =====
slide = add_chart_slide(
    "稼働台数の推移",
    [
        f"直近月の稼働台数は {int(稼働['稼働台数'].iloc[-1]):,}台",
        f"稼働契約数は {int(稼働['稼働契約数'].iloc[-1]):,}件",
        "契約が積み上がり、同時に稼働する台数が一貫して増加",
        "在庫計画・調達計画の基礎指標となる",
    ],
)
add_chart(slide, XL_CHART_TYPE.AREA,
          [str(p) for p in 稼働["計上月"]],
          {"稼働台数": list(稼働["稼働台数"])},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY], legend=False)

# ===== 18. カテゴリ別稼働 =====
slide = add_chart_slide(
    "カテゴリ別 稼働台数",
    [
        "家具・家電が台数ベースの大半を占める",
        "機材は台数こそ少ないが、売上への寄与は最大",
        "カテゴリごとに在庫回転の性格が異なる",
        "調達判断はカテゴリ別に分けて行うべき",
    ],
)
add_chart(slide, XL_CHART_TYPE.AREA_STACKED,
          [str(p) for p in カテゴリ稼働.index],
          {c: list(カテゴリ稼働[c]) for c in カテゴリ稼働.columns},
          0.5, 1.4, 8.6, 5.6,
          colors=[RGB_PRIMARY, RGB_SUB, RGB_GREEN])

# ===== 19. まとめ =====
add_text_slide(
    "まとめと示唆",
    [
        f"【成長】FY2025は売上 {売上伸び率:+.1f}%。件数・単価がともに伸びており成長の質は良好",
        f"【構造】継続収益が{継続比率:.1%}を占めるストック型。既存契約の積み上げが収益を支える",
        f"【リスク】上位10顧客で売上の{上位10比率:.1%}。少数顧客への依存度が高い",
        "【機会】機材は明細数14%で売上46%。高単価カテゴリの拡販余地が大きい",
        "【留意】延長率は契約期間によらず11〜14%で横ばい。長期契約の低い延長率は未完了によるもの",
        "【次の一手】主要顧客の維持・機材カテゴリの拡販・継続収益の積み上げの3点を優先",
    ],
    size=16,
)

# ===== 20. 付録 =====
add_text_slide(
    "付録 — 分析の前提と検証",
    [
        "売上定義: 明細計 + 配送料。契約金額合計列は派生列のため使用していない",
        "金額式: 明細計 = 数量 × 月額単価 × 契約期間 + 数量 × 取付費単価 (一致率100%)",
        "月次按分: 契約金額を契約期間の各月に配分。初月のみ初期費用を加算",
        "按分の検証: 展開後83,335行の合計が契約総額と1円の差もなく一致することを確認",
        "配送料は契約単位の費目のため、商品・カテゴリ別集計には含めていない",
        "延長率: 契約期間が長いほど未完了 (契約中) の割合が高く、そのままでは延長率が低く見える。"
        "本レポートでは「返却済+延長」に絞った値を併記している",
        "データはダミーデータ。実在の企業・個人とは関係ありません",
    ],
    size=16,
)

prs.save(PPTX_PATH)

所要 = time.perf_counter() - 開始時刻
枚数 = len(prs.slides._sldIdLst)
print()
print(f"完了: {PPTX_PATH}")
print(f"      スライド {枚数} 枚 / 所要 {所要:.1f} 秒")
