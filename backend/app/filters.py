"""共通フィルタの解釈と、SQLのWHERE句の組み立て。

全画面・全エンドポイントがこの1か所を通る。フィルタの意味をここに集約することで
「画面によって絞り込みの効き方が違う」事故を防ぐ。

ここで決めている約束ごとが3つある。

1. **空リストは「絞り込みなし」を意味する。**
   None と空リストを混在させない。値が1つでも入っていれば IN で絞る。

2. **カテゴリで絞り込んでいるときは配送料を含めない。**
   配送料は契約単位の費目で、商品やカテゴリには紐づかない。
   按分もしない (元データに無い情報を作ることになるため)。
   その結果、カテゴリ絞り込み中の売上は「明細計のみ」になる。
   画面ではこのことが分かるように is_shipping_included() の値を添えて返す。

3. **期間フィルタが当たる列は売上基準によって違う。**
   契約ベース → contracts.contract_date (いつ受注したか)
   按分ベース → monthly_revenue.month     (いつ計上したか)
   同じ「2024-04〜2026-03」でも意味が違うので、両方に同時に当てない。
"""

from dataclasses import dataclass, field


@dataclass
class Filters:
    """画面から渡ってくる絞り込み条件。

    date_from / date_to は "YYYY-MM" 形式。None なら期間で絞らない。
    リスト項目は空リストなら絞らない。
    """

    date_from: str | None = None
    date_to: str | None = None
    customer_type: list = field(default_factory=list)
    category: list = field(default_factory=list)
    region: list = field(default_factory=list)
    rental_months: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, 辞書):
        """dcc.Store やクエリパラメータの辞書から作る。

        キーが無い場合と None の場合を、どちらも「絞り込みなし」として扱う。
        """
        if 辞書 is None:
            return cls()

        def リストとして取る(キー):
            値 = 辞書.get(キー)
            if 値 is None:
                return []
            return list(値)

        return cls(
            date_from=辞書.get("date_from"),
            date_to=辞書.get("date_to"),
            customer_type=リストとして取る("customer_type"),
            category=リストとして取る("category"),
            region=リストとして取る("region"),
            rental_months=リストとして取る("rental_months"),
        )

    def has_category_filter(self):
        """カテゴリで絞り込んでいるか。"""
        return len(self.category) > 0

    def is_shipping_included(self):
        """この条件での売上に配送料が含まれるか。

        カテゴリで絞り込んでいるときは含めない (上の約束2)。
        """
        return not self.has_category_filter()

    def is_empty(self):
        """何も絞り込んでいないか。画面の「全データ」表示の判定に使う。"""
        指定あり = [
            self.date_from,
            self.date_to,
            self.customer_type,
            self.category,
            self.region,
            self.rental_months,
        ]
        for 項目 in 指定あり:
            if 項目:
                return False
        return True


class 条件ビルダー:
    """WHERE句とパラメータを組み立てる小さな入れ物。

    SQL文字列とパラメータがばらばらに増えていくのを防ぐために使う。
    """

    def __init__(self):
        self.条件一覧 = []
        self.パラメータ = []

    def add(self, sql, values=None):
        """条件を1つ足す。values を渡した場合は ? の数と個数を合わせること。"""
        self.条件一覧.append(sql)
        if values is not None:
            self.パラメータ.extend(values)

    def add_in(self, 列名, 値リスト):
        """IN 条件を足す。値リストが空なら何もしない (= 絞り込みなし)。"""
        if not 値リスト:
            return
        プレースホルダ = ", ".join(["?"] * len(値リスト))
        self.add(f"{列名} IN ({プレースホルダ})", 値リスト)

    def where_clause(self):
        """WHERE句を返す。条件が1つも無ければ空文字。"""
        if not self.条件一覧:
            return ""
        return "WHERE " + " AND ".join(self.条件一覧)

    def and_clause(self):
        """既にWHEREがあるSQLに続ける形で返す。条件が無ければ空文字。"""
        if not self.条件一覧:
            return ""
        return " AND " + " AND ".join(self.条件一覧)


def contract_conditions(f, alias="c", with_date=True):
    """contracts テーブルにかかる条件を組み立てる。

    with_date=False にすると契約日の範囲を外す。
    按分ベースでは期間を計上月 (monthly_revenue.month) に当てるため、
    契約日には当てない (上の約束3)。
    """
    ビルダー = 条件ビルダー()

    ビルダー.add_in(f"{alias}.customer_type", f.customer_type)
    ビルダー.add_in(f"{alias}.region", f.region)
    ビルダー.add_in(f"{alias}.rental_months", f.rental_months)

    if with_date:
        # contract_date は 'YYYY-MM-DD' の文字列。'YYYY-MM' と比べるため先頭7文字で切る
        if f.date_from:
            ビルダー.add(f"substr({alias}.contract_date, 1, 7) >= ?", [f.date_from])
        if f.date_to:
            ビルダー.add(f"substr({alias}.contract_date, 1, 7) <= ?", [f.date_to])

    return ビルダー


def item_conditions(f, alias="i"):
    """contract_items テーブルにかかる条件を組み立てる。"""
    ビルダー = 条件ビルダー()
    ビルダー.add_in(f"{alias}.category", f.category)
    return ビルダー


def month_conditions(f, alias="mr"):
    """monthly_revenue の計上月にかかる条件を組み立てる (按分ベース用)。"""
    ビルダー = 条件ビルダー()

    if f.date_from:
        ビルダー.add(f"{alias}.month >= ?", [f.date_from])
    if f.date_to:
        ビルダー.add(f"{alias}.month <= ?", [f.date_to])

    return ビルダー
