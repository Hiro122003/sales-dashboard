-- レンタル売上ダッシュボード スキーマ定義
--
-- 設計の要点:
--   ・Excelの「契約金額合計」列は保持しない。
--     契約粒度の値が全明細行にコピーされた派生列で、そのまま合計すると4.20倍に膨らむ。
--     必要なときは SUM(line_total) + shipping_fee で算出する。
--   ・shipping_fee は契約単位の費目なので contracts に置く。
--     Excelでは契約の先頭明細行にだけ入っている (残りは空欄)。
--   ・monthly_revenue は按分結果の事前計算テーブル。実行時に毎回展開しない。
--
-- IF NOT EXISTS で書いてあるのは、このファイルを初回投入とアップロードの
-- 両方から使い回すため。データの入れ替えは呼び出し側の責任とする。

CREATE TABLE IF NOT EXISTS contracts (
    contract_id   TEXT    PRIMARY KEY,
    contract_date DATE    NOT NULL,
    customer_type TEXT    NOT NULL,        -- 個人 / 法人
    customer_name TEXT    NOT NULL,
    region        TEXT    NOT NULL,
    rental_months INTEGER NOT NULL,
    end_date      DATE    NOT NULL,
    status        TEXT    NOT NULL,        -- 返却済 / 契約中 / 延長
    shipping_fee  INTEGER NOT NULL,        -- 契約単位の費目。商品別集計には含めない
    fiscal_year   INTEGER NOT NULL         -- 4月始まりの年度。契約日から事前計算
);

CREATE TABLE IF NOT EXISTS contract_items (
    item_id       TEXT    PRIMARY KEY,
    contract_id   TEXT    NOT NULL REFERENCES contracts(contract_id),
    category      TEXT    NOT NULL,        -- 家具 / 家電 / 機材
    product_name  TEXT    NOT NULL,
    quantity      INTEGER NOT NULL,
    monthly_price INTEGER NOT NULL,
    setup_fee     INTEGER NOT NULL,        -- 取付費「単価」。数量倍して使う
    line_total    INTEGER NOT NULL         -- 数量×月額単価×期間 + 数量×取付費単価
);

CREATE TABLE IF NOT EXISTS products (
    category     TEXT    NOT NULL,
    product_name TEXT    NOT NULL,
    monthly_min  INTEGER NOT NULL,
    monthly_max  INTEGER NOT NULL,
    setup_min    INTEGER NOT NULL,
    setup_max    INTEGER NOT NULL,
    PRIMARY KEY (category, product_name)
);

-- 按分済みの月次売上。契約1件につき rental_months 行できる。
-- 初期費用 (取付費 + 配送料) は経過月0の行にだけ計上する。
CREATE TABLE IF NOT EXISTS monthly_revenue (
    contract_id       TEXT    NOT NULL REFERENCES contracts(contract_id),
    month             TEXT    NOT NULL,    -- 計上月 (YYYY-MM)
    elapsed_month     INTEGER NOT NULL,    -- 経過月 (0始まり)
    monthly_amount    INTEGER NOT NULL,    -- その月の月額合計
    initial_amount    INTEGER NOT NULL,    -- 初期費用。経過月0以外は0
    recognized_amount INTEGER NOT NULL,    -- 認識売上 = monthly_amount + initial_amount
    PRIMARY KEY (contract_id, elapsed_month)
);

-- データ取り込みの履歴。最新行の uploaded_at を画面の「データ最終更新」に出す。
CREATE TABLE IF NOT EXISTS upload_history (
    id             INTEGER  PRIMARY KEY AUTOINCREMENT,
    filename       TEXT     NOT NULL,
    uploaded_at    DATETIME NOT NULL,
    file_size      INTEGER,
    item_count     INTEGER,
    contract_count INTEGER,
    total_revenue  INTEGER,
    status         TEXT     NOT NULL,      -- success / failed
    message        TEXT,                   -- 警告や失敗理由 (JSON)
    backup_path    TEXT
);

CREATE INDEX IF NOT EXISTS idx_contracts_date   ON contracts(contract_date);
CREATE INDEX IF NOT EXISTS idx_contracts_type   ON contracts(customer_type);
CREATE INDEX IF NOT EXISTS idx_contracts_region ON contracts(region);
CREATE INDEX IF NOT EXISTS idx_contracts_fy     ON contracts(fiscal_year);
CREATE INDEX IF NOT EXISTS idx_items_contract   ON contract_items(contract_id);
CREATE INDEX IF NOT EXISTS idx_items_category   ON contract_items(category);
CREATE INDEX IF NOT EXISTS idx_monthly_month    ON monthly_revenue(month);
CREATE INDEX IF NOT EXISTS idx_monthly_contract ON monthly_revenue(contract_id);

-- 稼働台数の集計は monthly_revenue と contract_items を結合するので重い。
-- 明細側を「被覆索引」にして、表本体を読まずに済ませる。
CREATE INDEX IF NOT EXISTS idx_items_contract_cat
    ON contract_items(contract_id, category, quantity);
CREATE INDEX IF NOT EXISTS idx_monthly_contract_month
    ON monthly_revenue(contract_id, month);
