"""PowerPointレポートの生成。

`scripts/export_report_native.py` (検証済み) を移植したもの。
FastAPI のダウンロードエンドポイントと CLI の両方がこの関数を呼ぶ。

★元スクリプトからの変更点★
    ・データの読み元を Excel から SQLite に変えた
    ・集計を自前で書かず **services/ の関数を呼ぶ**
      (画面・API・レポートで数字が食い違わないようにするため)

★画像を貼らない★
`python-pptx` の図表機能でネイティブのグラフとして埋め込む。
Plotly の PNG を貼る方式は採らない (生成33.5秒/1.8MB に対し、こちらは数秒/165KB。
受け取った人が PowerPoint 上でグラフを編集できる)。

★python-pptx の制約★
複合グラフ (棒+折れ線) と第2軸に対応していない。画面版と同じにできない3つは
    月次売上 (棒+折れ線2軸)  → 折れ線2本 (どちらも円なので同一軸で成立)
    ABC分析 (棒+累積線2軸)   → 棒と累積構成比を別スライドに分割
    稼働台数 (エリア+折れ線)  → 稼働台数のエリアのみ。契約数は要点欄に数値で記載
と置き換える。**第2軸を作ろうとしてXMLを直接操作しないこと。**

★全データの定型レポート★
画面の絞り込み条件は反映しない。常に同じ内容の配布用資料とする。
"""

import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from .. import config
from ..filters import Filters
from . import customers as customers_service  # noqa: I100
from . import meta as meta_service
from . import products as products_service
from . import revenue as revenue_service
from . import utilization as utilization_service

# ---------------------------------------------------------------
# 見た目 (theme.py と同じ色。notebook・画面・レポートで色を揃える)
# ---------------------------------------------------------------

JP_FONT = "Meiryo"

RGB_PRIMARY = RGBColor(0x4C, 0x78, 0xA8)
RGB_ACCENT = RGBColor(0xE4, 0x57, 0x56)
RGB_SUB = RGBColor(0xF5, 0x85, 0x18)
RGB_LIGHT = RGBColor(0xB7, 0xC4, 0xD8)
RGB_GREEN = RGBColor(0x54, 0xA2, 0x4B)
RGB_DARK = RGBColor(0x1F, 0x2A, 0x37)
RGB_GRAY = RGBColor(0x6B, 0x72, 0x80)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

ABC_RGB = {"A": RGB_ACCENT, "B": RGB_SUB, "C": RGB_LIGHT}

# ダウンロード時のファイル名
REPORT_FILENAME = "レンタル売上分析レポート.pptx"

# 付属データを読んだときに出るはずの値 (notebooks/01・02 で確定)
既知の総売上 = 2_009_825_000
既知の契約数 = 8_182
既知の明細数 = 26_531


class レポート生成中止(Exception):
    """数字が壊れているのでレポートを作らない、という意思表示。"""


# ---------------------------------------------------------------
# 検算 — 数字が壊れていたらレポートを作らずに止める
# ---------------------------------------------------------------


def 検算する(conn):
    """レポートを作る前に数字が壊れていないか確かめる。

    2種類の確認をしている。

    1. **按分の合計 = 契約売上の合計**
       どんなデータでも成り立つべき内部整合。合わなければ必ず止める。

    2. **総売上 = 2,009,825,000円**
       付属データを読んだときの既知の値。
       アップロード機能で別のデータに入れ替えている場合は当然ちがう値になるので、
       契約数・明細数が付属データと一致するときだけ確かめる。
       (この条件を付けないと、正しい別データでレポートが作れなくなる)
    """
    合計 = revenue_service.get_total_revenue(conn, Filters())
    総売上 = 合計["総売上"]

    按分合計 = conn.execute("SELECT SUM(recognized_amount) FROM monthly_revenue").fetchone()[0]

    if 按分合計 != 総売上:
        raise レポート生成中止(
            f"按分の合計が契約売上と一致しません (按分 {按分合計:,} / 契約売上 {総売上:,})。"
            "数字が壊れているためレポートを作りません"
        )

    付属データである = (
        合計["契約数"] == 既知の契約数 and 合計["明細数"] == 既知の明細数
    )
    if 付属データである and 総売上 != 既知の総売上:
        raise レポート生成中止(
            f"総売上が既知の値と違います (実際 {総売上:,} / 期待 {既知の総売上:,})。"
            "数字が壊れているためレポートを作りません"
        )

    return 総売上


# ---------------------------------------------------------------
# データ収集 — 集計は services を呼ぶ (自前で書かない)
# ---------------------------------------------------------------


def _年度内の月に並べ替える(月の番号):
    """4月を1、3月を12にする。年度内の並び順。"""
    if 月の番号 >= 4:
        return 月の番号 - 3
    return 月の番号 + 9


def データを集める(conn):
    """レポートに必要な数字を services から集めてまとめる。

    フィルタは掛けない (全データの定型レポートのため)。
    ただし按分ベースの図は、契約期間ぶん未来まで伸びると読みにくいので
    データ期間 (契約日の範囲) で切る。
    """
    全期間 = Filters()

    # 契約日の範囲を取る。按分の図をこの範囲で切る
    選択肢 = meta_service.get_filter_options(conn)
    データ期間 = Filters(date_from=選択肢["date_min"], date_to=選択肢["date_max"])

    データ = {}

    # --- 全体 ---
    データ["合計"] = revenue_service.get_total_revenue(conn, 全期間)
    データ["誤った合計"] = revenue_service.get_grain_trap_total(conn, 全期間)
    データ["期間"] = (選択肢["date_min"], 選択肢["date_max"])

    # 継続収益の比率はデータ期間内で出す (89.5% / 10.5%)。
    # 全期間で出すと未来の月額まで数えて94%になり、意味が変わる
    データ["内訳合計"] = revenue_service.get_revenue_composition(conn, データ期間)

    # --- 月次 ---
    データ["月次_契約"] = revenue_service.get_monthly_revenue(conn, 全期間, basis="contract")
    データ["月次_按分"] = revenue_service.get_monthly_revenue(conn, データ期間, basis="accrual")
    データ["内訳"] = revenue_service.get_revenue_breakdown(conn, データ期間)

    # --- 年度 ---
    データ["年度別"] = revenue_service.get_fiscal_summary(conn, 全期間)
    データ["年度月次"] = revenue_service.get_fiscal_monthly(conn, 全期間)

    # --- 商品 ---
    データ["ABC"] = products_service.get_abc(conn, 全期間)
    データ["カテゴリ"] = products_service.get_category_revenue(conn, 全期間)

    # --- 顧客 ---
    データ["顧客区分"] = customers_service.get_customer_summary(conn, 全期間)
    データ["集中度"] = customers_service.get_concentration(conn, 全期間)
    データ["地域"] = customers_service.get_region_revenue(conn, 全期間)

    # --- 稼働・継続 ---
    データ["稼働"] = utilization_service.get_monthly_utilization(conn, データ期間)
    データ["カテゴリ稼働"] = utilization_service.get_category_utilization(conn, データ期間)
    データ["延長率"] = utilization_service.get_extension_rate(conn, 全期間)
    データ["延長率全体"] = utilization_service.get_extension_summary(conn, 全期間)

    return データ


# ---------------------------------------------------------------
# PowerPoint の部品
# ---------------------------------------------------------------


def _テキスト枠(slide, left, top, width, height, text, size=18,
             bold=False, color=RGB_DARK, center=False):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True

    for 番号, 行 in enumerate(text.split("\n")):
        if 番号 == 0:
            段落 = frame.paragraphs[0]
        else:
            段落 = frame.add_paragraph()

        段落.text = 行
        段落.font.size = Pt(size)
        段落.font.bold = bold
        段落.font.color.rgb = color
        段落.font.name = JP_FONT
        if center:
            段落.alignment = PP_ALIGN.CENTER

    return box


def _帯(prs, slide, top, height, color):
    図形 = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(top), prs.slide_width, Inches(height)
    )
    図形.fill.solid()
    図形.fill.fore_color.rgb = color
    図形.line.fill.background()
    図形.shadow.inherit = False
    return 図形


def _見出し(prs, slide, タイトル):
    _帯(prs, slide, 0, 0.95, RGB_PRIMARY)
    _テキスト枠(slide, 0.55, 0.2, 12.2, 0.6, タイトル, size=25, bold=True, color=RGB_WHITE)


def _図表(slide, 種類, カテゴリ, 系列, left, top, width, height,
        colors=None, number_format="#,##0", legend=True, point_colors=None):
    """PowerPoint のネイティブ図表を1つ置く。

    系列       : {系列名: [値, ...]} の辞書
    colors     : 系列ごとの色
    point_colors: 1系列のとき、棒ごとに色を変える (ABCランクの塗り分けなど)
    """
    図表データ = CategoryChartData()
    図表データ.categories = カテゴリ
    for 系列名, 値 in 系列.items():
        図表データ.add_series(系列名, 値)

    枠 = slide.shapes.add_chart(
        種類, Inches(left), Inches(top), Inches(width), Inches(height), 図表データ
    )
    chart = 枠.chart

    # 日本語が化けないようフォントを指定する
    chart.font.size = Pt(11)
    chart.font.name = JP_FONT

    if legend and len(系列) > 1:
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    else:
        chart.has_legend = False

    if colors:
        for 番号, 系列オブジェクト in enumerate(chart.plots[0].series):
            if 番号 < len(colors):
                系列オブジェクト.format.fill.solid()
                系列オブジェクト.format.fill.fore_color.rgb = colors[番号]

    if point_colors:
        系列オブジェクト = chart.plots[0].series[0]
        for 番号, 色 in enumerate(point_colors):
            点 = 系列オブジェクト.points[番号]
            点.format.fill.solid()
            点.format.fill.fore_color.rgb = 色

    if 種類 != XL_CHART_TYPE.DOUGHNUT:
        chart.value_axis.tick_labels.number_format = number_format
        chart.value_axis.tick_labels.number_format_is_linked = False
        chart.value_axis.has_major_gridlines = True

    return chart


def _図のスライド(prs, タイトル, 要点):
    """左にグラフ、右に要点を置くスライドの土台。"""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _見出し(prs, slide, タイトル)

    本文 = []
    for 項目 in 要点:
        本文.append(f"■ {項目}")

    _テキスト枠(slide, 9.35, 1.5, 3.6, 5.4, "\n\n".join(本文), size=13)
    return slide


def _文字のスライド(prs, タイトル, 要点, size=17):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _見出し(prs, slide, タイトル)

    本文 = []
    for 項目 in 要点:
        本文.append(f"■ {項目}")

    _テキスト枠(slide, 0.7, 1.6, 11.9, 5.3, "\n\n".join(本文), size=size)
    return slide


def _列を取り出す(行一覧, キー):
    """辞書のリストから1列ぶんの値を取り出す。"""
    値一覧 = []
    for 行 in 行一覧:
        値一覧.append(行[キー])
    return 値一覧


# ---------------------------------------------------------------
# スライドの組み立て
# ---------------------------------------------------------------


def _スライドを作る(prs, データ):
    合計 = データ["合計"]
    総売上 = 合計["総売上"]
    内訳合計 = データ["内訳合計"]
    継続比率 = 内訳合計["継続収益比率"] / 100

    年度別 = データ["年度別"]
    集中度 = データ["集中度"]
    上位10比率 = 集中度[9]["revenue_share"] / 100 if len(集中度) >= 10 else 0

    # ===== 1. 表紙 =====
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _帯(prs, slide, 0, 7.5, RGB_PRIMARY)
    _テキスト枠(slide, 1.0, 2.4, 11.3, 1.2, "レンタル売上データ 分析レポート",
             size=44, bold=True, color=RGB_WHITE)
    _テキスト枠(slide, 1.0, 3.7, 11.3, 0.6,
             f"FY2024 - FY2025 ({データ['期間'][0]} 〜 {データ['期間'][1]})",
             size=20, color=RGB_WHITE)
    _テキスト枠(slide, 1.0, 4.5, 11.3, 1.2,
             f"契約 {合計['契約数']:,}件 / 明細 {合計['明細数']:,}件 / 顧客 {合計['顧客数']:,}件",
             size=16, color=RGB_WHITE)

    # ===== 2. エグゼクティブサマリー =====
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _見出し(prs, slide, "エグゼクティブサマリー")

    売上伸び率 = 0
    契約数伸び率 = 0
    単価伸び率 = 0
    if len(年度別) == 2:
        前年度 = 年度別[0]
        当年度 = 年度別[1]
        売上伸び率 = (当年度["revenue"] - 前年度["revenue"]) / 前年度["revenue"] * 100
        契約数伸び率 = (当年度["contract_count"] - 前年度["contract_count"]) / 前年度["contract_count"] * 100
        前年単価 = 前年度["revenue"] / 前年度["contract_count"]
        当年単価 = 当年度["revenue"] / 当年度["contract_count"]
        単価伸び率 = (当年単価 - 前年単価) / 前年単価 * 100

    指標一覧 = [
        ("総売上 (2年分)", f"{総売上/1e8:.1f}億円", "明細計 + 配送料"),
        ("前年比", f"+{売上伸び率:.1f}%", "FY2024 → FY2025"),
        ("継続収益比率", f"{継続比率:.1%}", "ストック型の事業構造"),
        ("上位10顧客", f"{上位10比率:.1%}", "売上に占める割合"),
    ]
    幅 = 12.4 / len(指標一覧)
    for 番号, (ラベル, 値, 補足) in enumerate(指標一覧):
        左 = 0.45 + 番号 * 幅
        _テキスト枠(slide, 左, 1.9, 幅 - 0.2, 0.5, ラベル, size=14, color=RGB_GRAY, center=True)
        _テキスト枠(slide, 左, 2.5, 幅 - 0.2, 1.2, 値, size=38, bold=True,
                 color=RGB_PRIMARY, center=True)
        _テキスト枠(slide, 左, 3.9, 幅 - 0.2, 0.8, 補足, size=12, color=RGB_GRAY, center=True)

    _テキスト枠(slide, 0.55, 5.2, 12.2, 1.8,
             "本レポートは2年分のレンタル契約データを分析したもの。\n"
             "売上は堅調に成長しており、収益の約9割が継続課金による。\n"
             "一方で少数の法人顧客への依存度が高い点はリスクとして認識が必要。", size=16)

    # ===== 3. データ概要 =====
    _文字のスライド(
        prs,
        "分析データの概要",
        [
            f"対象期間: {データ['期間'][0]} 〜 {データ['期間'][1]} (日本の年度でちょうど2年分)",
            f"データ量: 契約 {合計['契約数']:,}件 / 明細 {合計['明細数']:,}件 / "
            f"顧客 {合計['顧客数']:,}件 / 商品 {len(データ['ABC'])}種",
            "商品カテゴリ: 家具・家電・機材の3種。機材は法人のみ、個人は家具・家電のみという構造",
            "契約期間: 1・3・6・12・24・36ヶ月の6水準。最多は12ヶ月",
            "データ品質: 欠損は配送料列のみ (仕様)。商品マスタとの整合率は100%",
        ],
    )

    # ===== 4. 売上の算出方法 (粒度トラップ) =====
    誤った合計 = データ["誤った合計"]
    slide = _図のスライド(
        prs,
        "【前提】売上の算出方法を確定させる",
        [
            "元データの「契約金額合計」列は、契約単位の値が全明細行にコピーされた派生列",
            f"そのまま合計すると {誤った合計/1e8:.1f}億円 となり、"
            f"実際の {総売上/1e8:.1f}億円 の {誤った合計/総売上:.2f}倍 に膨らむ",
            "本レポートの売上はすべて「明細計 + 配送料」で算出",
            "金額式は一致率100%で検算済み",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        ["誤: 明細行のまま合計", "正: 明細計 + 配送料"],
        {"総額 (円)": [誤った合計, 総売上]},
        0.5, 1.4, 8.6, 5.6,
        point_colors=[RGB_ACCENT, RGB_PRIMARY], legend=False)

    # ===== 5. 売上の2つの見方 =====
    # 画面版は棒+折れ線の2軸。python-pptx は2軸に対応しないので折れ線2本にする
    # (どちらも単位が円なので同一軸で成立する)
    月ラベル = _列を取り出す(データ["月次_契約"], "month")
    slide = _図のスライド(
        prs,
        "売上には2つの見方がある",
        [
            "契約ベース: 契約日に契約総額を全額計上。営業の受注成果",
            "按分ベース: 契約期間の各月に月額を配分。事業の収益実態",
            "契約ベースは3月に山ができるが、これは長期契約の総額が契約月に集中するため",
            "按分ベースで見ると収益は着実に積み上がっている",
        ],
    )
    _図表(slide, XL_CHART_TYPE.LINE_MARKERS, 月ラベル,
        {
            "契約ベース (受注高)": _列を取り出す(データ["月次_契約"], "revenue"),
            "按分ベース (認識売上)": _列を取り出す(データ["月次_按分"], "revenue"),
        },
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_LIGHT, RGB_ACCENT])

    # ===== 6. 収益構造 =====
    合計_月額 = 内訳合計["継続収益"]
    合計_初期 = 内訳合計["初期費用"]
    slide = _図のスライド(
        prs,
        "収益構造 — ストック型ビジネス",
        [
            f"月額 (継続収益): {合計_月額/1e8:.2f}億円 ({継続比率:.1%})",
            f"初期費用 (取付+配送): {合計_初期/1e8:.2f}億円 ({1-継続比率:.1%})",
            "売上の約9割が毎月積み上がる継続収益",
            "既存契約の積み上げにより、新規受注がなくても一定の収益が見込める",
            f"※ この比率は {データ['期間'][0]}〜{データ['期間'][1]} に計上される分での割合",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_STACKED,
        _列を取り出す(データ["内訳"], "month"),
        {
            "月額 (継続収益)": _列を取り出す(データ["内訳"], "月額"),
            "初期費用 (取付+配送)": _列を取り出す(データ["内訳"], "初期費用"),
        },
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY, RGB_SUB])

    # ===== 7. 年度比較 =====
    slide = _図のスライド(
        prs,
        f"年度比較 — FY2025は売上 {売上伸び率:.0f}% 成長",
        [
            f"売上 {売上伸び率:+.1f}%",
            f"契約数 {契約数伸び率:+.1f}%",
            f"平均契約額 {単価伸び率:+.1f}%",
            "件数と単価の両方が伸びており、成長の質が良い",
            "顧客数はほぼ横ばい。既存顧客の取引拡大が成長の主因",
        ],
    )
    年度ラベル = []
    for 行 in 年度別:
        年度ラベル.append(f"FY{行['fiscal_year']}")

    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, 年度ラベル,
        {"売上 (円)": _列を取り出す(年度別, "revenue")},
        0.5, 1.4, 4.3, 5.6,
        point_colors=[RGB_LIGHT, RGB_PRIMARY], legend=False)
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED, 年度ラベル,
        {"契約数 (件)": _列を取り出す(年度別, "contract_count")},
        4.9, 1.4, 4.3, 5.6,
        point_colors=[RGB_LIGHT, RGB_SUB], legend=False)

    # ===== 8. 季節性 =====
    # 年度 × 年度内の月 の表に組み直す
    年度一覧 = sorted({行["fiscal_year"] for 行 in データ["年度月次"]})
    月の並び = [4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]

    年度ごとの月次 = {}
    for 年度 in 年度一覧:
        月ごとの売上 = {}
        for 行 in データ["年度月次"]:
            if 行["fiscal_year"] == 年度:
                月ごとの売上[行["month_num"]] = 行["revenue"]

        年度1本ぶん = []
        for 月 in 月の並び:
            年度1本ぶん.append(月ごとの売上.get(月))
        年度ごとの月次[f"FY{年度}"] = 年度1本ぶん

    slide = _図のスライド(
        prs,
        "季節性 — 3月と9月に需要が集中",
        [
            "3月が突出、9月が第二の山",
            "年度末の予算消化と、下期開始のタイミングによる法人需要",
            "季節変動が大きいため、前月比ではなく前年同月比で評価すべき",
            "FY2025は全月でFY2024を上回っている",
        ],
    )
    _図表(slide, XL_CHART_TYPE.LINE_MARKERS,
        [f"{m}月" for m in 月の並び],
        年度ごとの月次,
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_LIGHT, RGB_PRIMARY])

    # ===== 9. ABC分析 (棒) =====
    # 画面版は棒+累積線の2軸。python-pptx は2軸に対応しないので
    # 棒と累積構成比を別スライドに分ける
    ABC = データ["ABC"]
    Aランク = []
    for 行 in ABC:
        if 行["abc"] == "A":
            Aランク.append(行)

    Aランク売上 = 0
    for 行 in Aランク:
        Aランク売上 += 行["revenue"]

    明細計合計 = 合計["明細計"]
    Aランク比率 = Aランク売上 / 明細計合計 if 明細計合計 else 0

    棒の色 = []
    for 行 in ABC:
        棒の色.append(ABC_RGB[行["abc"]])

    slide = _図のスライド(
        prs,
        "商品分析 — ABC分析 (赤=A 橙=B 灰=C)",
        [
            f"上位{len(Aランク)}商品 (全{len(ABC)}商品) で売上の{Aランク比率:.1%}を占める",
            "Aランク商品は在庫確保と調達の優先度が高い",
            "Cランクは取扱継続の要否を検討する余地がある",
            "測量機・監視カメラなど高単価の機材が上位を占める",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        _列を取り出す(ABC, "product_name"),
        {"売上 (円)": _列を取り出す(ABC, "revenue")},
        0.5, 1.4, 8.6, 5.6,
        point_colors=棒の色, legend=False)

    # ===== 10. 累積構成比 (パレートの代替) =====
    累積 = []
    for 行 in ABC:
        累積.append(round(行["cumulative_share"], 1))

    slide = _図のスライド(
        prs,
        "商品分析 — 累積構成比",
        [
            "売上の多い順に並べたときの累積構成比",
            f"{len(Aランク)}商品で80%に到達する",
            "上位への集中は中程度。極端な偏りではない",
            "複数商品でバランスよく売上を構成している",
        ],
    )
    _図表(slide, XL_CHART_TYPE.LINE_MARKERS,
        _列を取り出す(ABC, "product_name"),
        {"累積構成比 (%)": 累積},
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY], number_format="0", legend=False)

    # ===== 11. 件数と金額の逆転 =====
    カテゴリ = データ["カテゴリ"]
    機材 = None
    for 行 in カテゴリ:
        if 行["category"] == "機材":
            機材 = 行

    slide = _図のスライド(
        prs,
        "商品分析 — 件数と金額で順位が逆転する",
        [
            f"機材は明細数{機材['item_share']:.1f}%だが、売上では{機材['revenue_share']:.1f}%を占める"
            if 機材 else "カテゴリによって単価が大きく異なる",
            "測量機 (月額8,000〜20,000円) など高単価商品が含まれるため",
            "家具・家電は件数が多いが単価が低い",
            "件数ベースの指標だけを見ると収益の実態を見誤る",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        _列を取り出す(カテゴリ, "category"),
        {
            "明細数の割合 (%)": [round(行["item_share"], 1) for 行 in カテゴリ],
            "売上の割合 (%)": [round(行["revenue_share"], 1) for 行 in カテゴリ],
        },
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_LIGHT, RGB_ACCENT], number_format="0")

    # ===== 12. カテゴリ構成 =====
    slide = _図のスライド(
        prs,
        "カテゴリ別 売上構成",
        [
            "機材が売上の最大セグメント",
            "機材は法人専用、個人は家具・家電のみという明確な構造",
            "顧客区分によって取扱商材が完全に分かれている",
            "セグメント別の施策設計が必要",
            "※ 配送料は契約単位の費目のためカテゴリ別集計には含めていない",
        ],
    )
    chart = _図表(slide, XL_CHART_TYPE.DOUGHNUT,
                _列を取り出す(カテゴリ, "category"),
                {"売上": _列を取り出す(カテゴリ, "revenue")},
                0.5, 1.4, 8.6, 5.6, legend=False)
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False

    # ===== 13. 顧客区分 =====
    顧客区分 = データ["顧客区分"]
    区分ごと = {}
    for 行 in 顧客区分:
        区分ごと[行["customer_type"]] = 行

    要点 = []
    for 区分名 in ["個人", "法人"]:
        if 区分名 in 区分ごと:
            行 = 区分ごと[区分名]
            要点.append(
                f"{区分名}: {行['customer_count']:,}件 / 平均LTV {int(行['ltv']):,}円"
            )
    if "個人" in 区分ごと and "法人" in 区分ごと:
        倍率 = 区分ごと["法人"]["ltv"] / 区分ごと["個人"]["ltv"]
        要点.append(f"法人のLTVは個人の約{倍率:.0f}倍")
    要点.append("顧客数では個人が94%を占めるが、売上構成は正反対")

    slide = _図のスライド(prs, "顧客分析 — 法人18社が売上の79%", 要点)
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        _列を取り出す(顧客区分, "customer_type"),
        {"売上 (円)": _列を取り出す(顧客区分, "revenue")},
        0.5, 1.4, 8.6, 5.6,
        point_colors=[RGB_PRIMARY, RGB_SUB], legend=False)

    # ===== 14. 集中度 =====
    # 325点は多すぎるので8件ごとに間引く
    間引いた集中度 = 集中度[::8]

    上位20 = 集中度[19]["revenue_share"] if len(集中度) >= 20 else 0
    上位50 = 集中度[49]["revenue_share"] if len(集中度) >= 50 else 0

    slide = _図のスライド(
        prs,
        "顧客分析 — 売上の集中度が高い",
        [
            f"上位10顧客 (全体の{10/len(集中度)*100:.1f}%) で売上の{上位10比率:.1%}",
            f"上位20顧客で{上位20:.1f}%、上位50顧客で{上位50:.1f}%",
            "少数の大口顧客に強く依存した収益構造",
            "主要顧客の離反は事業インパクトが大きく、関係維持が最重要課題",
        ],
    )
    _図表(slide, XL_CHART_TYPE.LINE,
        [f"{行['customer_share']:.0f}%" for 行 in 間引いた集中度],
        {"売上の累積構成比 (%)": [round(行["revenue_share"], 1) for 行 in 間引いた集中度]},
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY], number_format="0", legend=False)

    # ===== 15. 地域別 =====
    地域 = データ["地域"]
    slide = _図のスライド(
        prs,
        "地域別 売上",
        [
            "東京都が最大。首都圏 (東京・神奈川・埼玉・千葉) で大半を占める",
            "大阪・愛知・福岡が続く",
            "地方は件数・金額ともに限定的",
            "エリア拡大と既存エリアの深耕、どちらを優先するか判断が必要",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        _列を取り出す(地域, "region"),
        {"売上 (円)": _列を取り出す(地域, "revenue")},
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY], legend=False)

    # ===== 16. 延長率 (打ち切りの説明) =====
    延長率 = データ["延長率"]
    全体 = データ["延長率全体"]

    未確定の件数 = 0
    for 行 in 延長率:
        if 行["settled_count"] == 0:
            未確定の件数 += 行["active_count"]

    slide = _図のスライド(
        prs,
        "延長率 — 見かけの傾向に注意 (打ち切り)",
        [
            "全契約で見ると契約期間が長いほど延長率が低いように見える",
            f"しかし36ヶ月契約は{未確定の件数:,}件すべてが「契約中」= まだ1件も終わっていない",
            "延長率0%は「延長しなかった」ではなく「まだ分からない」",
            "返却済+延長のみで比較すると 11〜14% でほぼ横ばい。相関は消える",
            f"全体では 全契約{全体['rate_all']:.2f}% / 返却済+延長{全体['rate_settled']:.2f}%",
        ],
    )
    _図表(slide, XL_CHART_TYPE.COLUMN_CLUSTERED,
        [f"{行['rental_months']}ヶ月" for 行 in 延長率],
        {
            "全契約 (契約中を含む)": [round(行["rate_all"], 1) for 行 in 延長率],
            # 確定分が0件のところは None にして棒を出さない (0% と誤読させないため)
            "返却済+延長のみ": [
                None if 行["rate_settled"] is None else round(行["rate_settled"], 1)
                for 行 in 延長率
            ],
        },
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_LIGHT, RGB_ACCENT], number_format="0.0")

    # ===== 17. 稼働台数 =====
    # 画面版はエリア+折れ線の2軸。python-pptx は2軸に対応しないので
    # エリアだけにして、契約数は要点欄に数値で書く
    稼働 = データ["稼働"]
    slide = _図のスライド(
        prs,
        "稼働台数の推移",
        [
            f"直近月の稼働台数は {稼働[-1]['unit_count']:,}台",
            f"稼働契約数は {稼働[-1]['contract_count']:,}件",
            "契約が積み上がり、同時に稼働する台数が一貫して増加",
            "在庫計画・調達計画の基礎指標となる",
        ],
    )
    _図表(slide, XL_CHART_TYPE.AREA,
        _列を取り出す(稼働, "month"),
        {"稼働台数": _列を取り出す(稼働, "unit_count")},
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY], legend=False)

    # ===== 18. カテゴリ別稼働 =====
    カテゴリ稼働 = データ["カテゴリ稼働"]
    月一覧 = sorted({行["month"] for 行 in カテゴリ稼働})
    カテゴリ一覧 = sorted({行["category"] for 行 in カテゴリ稼働})

    台数表 = {}
    for 行 in カテゴリ稼働:
        台数表[(行["month"], 行["category"])] = 行["unit_count"]

    系列 = {}
    for カテゴリ名 in カテゴリ一覧:
        値一覧 = []
        for 月 in 月一覧:
            値一覧.append(台数表.get((月, カテゴリ名), 0))
        系列[カテゴリ名] = 値一覧

    slide = _図のスライド(
        prs,
        "カテゴリ別 稼働台数",
        [
            "家具・家電が台数ベースの大半を占める",
            "機材は台数こそ少ないが、売上への寄与は最大",
            "カテゴリごとに在庫回転の性格が異なる",
            "調達判断はカテゴリ別に分けて行うべき",
        ],
    )
    _図表(slide, XL_CHART_TYPE.AREA_STACKED, 月一覧, 系列,
        0.5, 1.4, 8.6, 5.6,
        colors=[RGB_PRIMARY, RGB_SUB, RGB_GREEN])

    # ===== 19. まとめ =====
    _文字のスライド(
        prs,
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
    _文字のスライド(
        prs,
        "付録 — 分析の前提と検証",
        [
            "売上定義: 明細計 + 配送料。契約金額合計列は派生列のため使用していない",
            "金額式: 明細計 = 数量 × 月額単価 × 契約期間 + 数量 × 取付費単価 (一致率100%)",
            "月次按分: 契約金額を契約期間の各月に配分。初月のみ初期費用を加算",
            f"按分の検証: 展開後の合計が契約総額 ({総売上:,}円) と1円の差もなく一致することを確認",
            "配送料は契約単位の費目のため、商品・カテゴリ別集計には含めていない",
            "延長率: 契約期間が長いほど未完了 (契約中) の割合が高く、そのままでは延長率が低く見える。"
            "本レポートでは「返却済+延長」に絞った値を併記している",
            "データはダミーデータ。実在の企業・個人とは関係ありません",
        ],
        size=16,
    )


# ---------------------------------------------------------------
# 生成とキャッシュ
# ---------------------------------------------------------------


def build_report(conn):
    """レポートを組み立ててバイト列で返す。

    **最初に検算する。数字が壊れていたらレポートを作らずに止める。**
    """
    検算する(conn)

    データ = データを集める(conn)

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    _スライドを作る(prs, データ)

    書き出し先 = io.BytesIO()
    prs.save(書き出し先)

    return 書き出し先.getvalue()


def get_report_bytes(conn, use_cache=True):
    """レポートのバイト列を返す。キャッシュがあればそれを返す。

    キャッシュは data/cache/report.pptx。
    アップロードで新しいデータを取り込むと消される (services/upload.py)。
    """
    if use_cache and config.REPORT_CACHE_PATH.exists():
        return config.REPORT_CACHE_PATH.read_bytes()

    中身 = build_report(conn)
    save_cache(中身)

    return 中身


def save_cache(中身):
    """生成したレポートをキャッシュに保存する。"""
    config.REPORT_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.REPORT_CACHE_PATH.write_bytes(中身)


def clear_cache():
    """キャッシュを捨てる。データを入れ替えたときに呼ぶ。"""
    if config.REPORT_CACHE_PATH.exists():
        config.REPORT_CACHE_PATH.unlink()
