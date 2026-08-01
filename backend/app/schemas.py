"""APIのレスポンス型 (Pydanticモデル)。

services/ の関数は日本語のキーを返すものと英語のキーを返すものが混在している
(集計の中では日本語の方が読みやすいため)。
APIとして外に出すときは **JSONのキーを英語に揃える**。Next.js側で扱いやすくするため。

そのため各モデルは **validation_alias** に日本語キーを書いてある。
    ・入力 (services の辞書) は validation_alias = 日本語キーで受ける
    ・出力 (JSON) はフィールド名 = 英語で返す

`alias` ではなく `validation_alias` を使う理由:
FastAPI はレスポンスを by_alias=True で書き出すため、`alias` を指定すると
**JSONのキーまで日本語になってしまう**。validation_alias は入力側にしか効かないので、
受け取りは日本語キー・出力は英語キー、という狙いどおりになる。

この変換をここ1か所に閉じ込めることで、services も画面も自然な名前のまま書ける。
"""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Basis(str, Enum):
    """売上の基準。どちらで見ているかを常に明示させるためEnumにする。"""

    contract = "contract"  # 契約ベース。契約日に契約総額を全額計上 (受注高)
    accrual = "accrual"  # 按分ベース。契約期間の各月に配分 (認識売上)


class 日本語キー対応(BaseModel):
    """services の日本語キー辞書をそのまま model_validate できるようにする土台。"""

    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------
# 共通・メタ
# ---------------------------------------------------------------


class HealthResponse(BaseModel):
    status: str
    database: str
    contract_count: int


class FilterOptions(BaseModel):
    """フィルタの選択肢。値はDBの中身から作るのでデータ差し替えに追従する。"""

    customer_type: list[str]
    category: list[str]
    region: list[str]
    rental_months: list[int]
    status: list[str]
    date_min: str
    date_max: str
    # 按分は契約期間ぶん未来まで伸びるので、契約日の範囲とは別に持つ
    accrual_month_min: str
    accrual_month_max: str


class LastUpdated(BaseModel):
    filename: str
    uploaded_at: str
    item_count: int
    contract_count: int
    total_revenue: int


class BasketSummary(BaseModel):
    """バスケットの概要。バスケットの単位は契約。"""

    contract_count: int
    product_count: int
    avg_products: float


class CooccurrenceMatrix(BaseModel):
    """商品の共起行列。

    対角成分 (その商品単体の出現回数) は 0 にしてある。
    そのままだと値が大きすぎて他のマスが見えなくなるため、
    単体の出現回数は single_counts に分けて返す。
    """

    products: list[str]
    matrix: list[list[int]]
    single_counts: list[int]


class AssociationRule(BaseModel):
    """アソシエーションルール1件。

    support    … その組み合わせが全契約のうち何割で出るか
    confidence … 条件の商品を借りた契約のうち、結果の商品も借りた割合
    lift       … 偶然より何倍出やすいか。1.0より大きいほど関係が強い
    """

    antecedents: str
    consequents: str
    antecedent_items: list[str]
    consequent_items: list[str]
    support: float
    confidence: float
    lift: float
    customer_type: str | None = None


class UploadCheck(BaseModel):
    """検証項目1つぶんの結果。

    status は ok / warning / error。
        error   … 構造の問題。取り込めない
        warning … 内容の問題。取り込むかはユーザーが決める
    """

    name: str
    status: str
    message: str


class UploadSummary(BaseModel):
    """読み込んだデータの要約。取り込む前に画面で見せる。"""

    item_count: int
    contract_count: int
    customer_count: int
    total_revenue: int
    line_total: int
    shipping_fee: int
    monthly_rows: int
    period_from: str
    period_to: str


class UploadValidation(BaseModel):
    """検証レポート。**この時点ではDBに一切触れていない。**"""

    ok: bool
    filename: str
    file_size: int
    checks: list[UploadCheck]
    warnings: list[str]
    errors: list[str]
    summary: UploadSummary | None = None


class UploadResult(BaseModel):
    """取り込みの結果。

    success が False のとき、**既存のデータはそのまま残っている**。
    """

    success: bool
    message: str
    report: UploadValidation
    backup_path: str | None = None


class UploadHistoryRow(BaseModel):
    id: int
    filename: str
    uploaded_at: str
    file_size: int | None = None
    item_count: int | None = None
    contract_count: int | None = None
    total_revenue: int | None = None
    status: str
    message: str | None = None
    backup_path: str | None = None


class AppliedFilters(BaseModel):
    """このレスポンスがどの条件で集計されたか。画面のヘッダー表示に使う。"""

    date_from: str | None = None
    date_to: str | None = None
    customer_type: list[str] = []
    category: list[str] = []
    region: list[str] = []
    rental_months: list[int] = []
    # カテゴリで絞ると配送料が売上から外れる。その状態かどうか
    shipping_included: bool = True


# ---------------------------------------------------------------
# 売上
# ---------------------------------------------------------------


class RatioPeriod(日本語キー対応):
    """継続収益比率をどの期間で割ったか。"""

    start: str | None = Field(default=None, validation_alias="開始")
    end: str | None = Field(default=None, validation_alias="終了")


class KpiResponse(日本語キー対応):
    """KPIカード用。

    ratio_period に注意。継続収益比率は按分をどこまで数えるかで変わる。
        期間指定なし          … 94.0% / 6.0%  (2029-02まで含む)
        2024-04〜2026-03指定 … 89.5% / 10.5%
    画面ではどちらの期間かを必ず併記すること。
    """

    total_revenue: int = Field(validation_alias="総売上")
    line_total: int = Field(validation_alias="明細計")
    shipping_fee: int = Field(validation_alias="配送料")
    shipping_included: bool = Field(validation_alias="配送料を含む")
    contract_count: int = Field(validation_alias="契約数")
    customer_count: int = Field(validation_alias="顧客数")
    item_count: int = Field(validation_alias="明細数")
    avg_contract: float = Field(validation_alias="平均契約額")
    recurring_revenue: int = Field(validation_alias="継続収益")
    initial_revenue: int = Field(validation_alias="初期費用")
    recurring_ratio: float = Field(validation_alias="継続収益比率")
    initial_ratio: float = Field(validation_alias="初期費用比率")
    ratio_period: RatioPeriod = Field(validation_alias="比率の対象期間")


class MonthlyRevenuePoint(BaseModel):
    month: str
    revenue: int
    contract_count: int


class RevenueBreakdownPoint(日本語キー対応):
    """認識売上の内訳。積み上げ棒グラフ用。"""

    month: str
    recurring: int = Field(validation_alias="月額")
    initial: int = Field(validation_alias="初期費用")


class FiscalSummaryRow(BaseModel):
    fiscal_year: int
    revenue: int
    contract_count: int
    customer_count: int


class FiscalMonthlyRow(BaseModel):
    fiscal_year: int
    month: str
    month_num: int
    # 年度内の並び順 (4月=1 … 3月=12)
    fiscal_month: int
    revenue: int
    contract_count: int


class WaterfallRow(日本語キー対応):
    """FY2024→FY2025 の増減分解。配送料はカテゴリに按分せず単独項目にする。"""

    item: str = Field(validation_alias="項目")
    fy2024: int
    fy2025: int
    change: int = Field(validation_alias="増減")


# ---------------------------------------------------------------
# 商品
# ---------------------------------------------------------------


class CategoryRevenueRow(BaseModel):
    """カテゴリ別売上。**配送料を含まない** (line_total のみ)。

    3カテゴリを足しても総売上にならず、差の 31,417,100円 が配送料。
    """

    category: str
    revenue: int
    item_count: int
    quantity: int
    contract_count: int
    revenue_share: float
    item_share: float


class AbcRow(BaseModel):
    product_name: str
    category: str
    revenue: int
    quantity: int
    item_count: int
    contract_count: int
    rank: int
    share: float
    cumulative_share: float
    abc: str


class CategoryByCustomerTypeRow(BaseModel):
    customer_type: str
    category: str
    revenue: int
    item_count: int
    quantity: int


class ProductScatterRow(BaseModel):
    product_name: str
    category: str
    revenue: int
    quantity: int
    item_count: int
    avg_monthly_price: float


class ProductMonthlyRow(BaseModel):
    product_name: str
    category: str
    month: str
    revenue: int
    quantity: int


class ProductMasterRow(BaseModel):
    category: str
    product_name: str
    monthly_min: int
    monthly_max: int
    setup_min: int
    setup_max: int


# ---------------------------------------------------------------
# 顧客
# ---------------------------------------------------------------


class CustomerSummaryRow(BaseModel):
    """顧客区分別。ltv は2年間の累計売上であり生涯価値の推定ではない。"""

    customer_type: str
    customer_count: int
    contract_count: int
    revenue: int
    ltv: float
    contracts_per_customer: float
    avg_contract: float


class TopCustomerRow(BaseModel):
    customer_name: str
    customer_type: str
    region: str
    contract_count: int
    revenue: int
    avg_contract: float
    first_contract: str
    last_contract: str
    rank: int
    share: float


class ConcentrationPoint(BaseModel):
    """集中度カーブの1点。均等なら customer_share と revenue_share が一致する。"""

    rank: int
    customer_name: str
    customer_type: str
    revenue: int
    cumulative_revenue: int
    customer_share: float
    revenue_share: float


class RepeatRow(BaseModel):
    repeat_group: str
    customer_type: str
    customer_count: int
    contract_count: int
    revenue: int


class RegionRow(BaseModel):
    region: str
    revenue: int
    contract_count: int
    customer_count: int
    share: float


# ---------------------------------------------------------------
# 稼働・継続
# ---------------------------------------------------------------


class UtilizationPoint(BaseModel):
    month: str
    unit_count: int
    contract_count: int


class CategoryUtilizationPoint(BaseModel):
    month: str
    category: str
    unit_count: int
    contract_count: int


class StatusSummaryRow(BaseModel):
    status: str
    contract_count: int
    revenue: int
    share: float


class ExtensionRateRow(BaseModel):
    """契約期間別の延長率。**2つの母集団を必ず両方返す。**

    rate_all      … 延長 / 全契約 (まだ結果の出ていない契約中を分母に含む)
    rate_settled  … 延長 / (返却済 + 延長) (結果が確定した契約だけ)

    36ヶ月契約は422件すべてが契約中で settled_count が0になるため、
    rate_settled は **null** を返す。0% と表示してはいけない
    (「延長しなかった」ではなく「まだ分からない」)。
    """

    rental_months: int
    total_count: int
    active_count: int
    extended_count: int
    returned_count: int
    settled_count: int
    rate_all: float | None
    rate_settled: float | None


class ExtensionSummary(BaseModel):
    total_count: int
    active_count: int
    extended_count: int
    returned_count: int
    settled_count: int
    rate_all: float | None
    rate_settled: float | None


class ExtensionByCategoryRow(BaseModel):
    """契約期間 × カテゴリ の延長率。

    1契約が複数カテゴリを持つ場合は各カテゴリで数えるため、
    契約数を足すと全契約数を超える。カテゴリ内での比較に使うこと。
    """

    rental_months: int
    category: str
    total_count: int
    active_count: int
    extended_count: int
    returned_count: int
    settled_count: int
    rate_all: float | None
    rate_settled: float | None


class CohortPoint(BaseModel):
    cohort_month: str
    elapsed_month: int
    contract_count: int
    retention: float
