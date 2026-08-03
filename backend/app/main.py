"""FastAPI アプリケーション本体。

    .\\.venv\\Scripts\\python -m uvicorn backend.app.main:app --reload --port 8000

構成:
    /api/*   JSON API (Next.js と外部向け)
    /docs    OpenAPI のドキュメント
    /dash/*  Dash ダッシュボード (フェーズ4以降でマウントする)

APIもDashも services/ の関数を直接呼ぶ。
Dashが自分のプロセスのHTTP APIを叩くことはしない (無駄な往復になるため)。
"""

from a2wsgi import WSGIMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .dashboard.app import create_dash_app
from .routers import (
    customers,
    meta,
    ml,
    products,
    report,
    revenue,
    upload,
    utilization,
)

説明 = """
レンタル事業の売上・顧客・商品・稼働を集計して返すAPI。

### このAPIを読むときに知っておくべきこと

**1. 売上は「明細計 + 配送料」で算出している (総額 2,009,825,000円)**

元Excelの「契約金額合計」列は契約単位の値が全明細行にコピーされた派生列で、
そのまま合計すると4.20倍 (84.4億円) に膨らむ。そのためDBには保持していない。

**2. カテゴリで絞り込むと売上から配送料が外れる**

配送料は契約単位の費目で、商品やカテゴリには紐づかない (按分もしない)。
`category` を指定したレスポンスでは `shipping_included` が `false` になり、
売上は明細計のみの 1,978,407,900円 が上限になる。

**3. 売上には契約ベースと按分ベースの2つがある**

`/api/revenue/monthly` の `basis` で切り替える。期間を指定しなければ合計は一致するが、
契約ベースは2026-03で終わり、按分ベースは契約期間ぶん先の2029-02まで続く。

**4. 延長率には打ち切り (censoring) がある**

`/api/status/extension` は `rate_all` と `rate_settled` の2つを返す。
36ヶ月契約は422件すべてが契約中でまだ1件も終わっていないため、
`rate_settled` は `null` になる。0%と表示してはいけない。
"""

app = FastAPI(
    title="レンタル売上ダッシュボード API",
    description=説明,
    version="0.3.0",
)

# Next.js (:3000) とはポートが違うため、ブラウザからの呼び出しにCORSの許可が要る
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(meta.router)
app.include_router(revenue.router)
app.include_router(products.router)
app.include_router(customers.router)
app.include_router(utilization.router)
app.include_router(upload.router)
app.include_router(report.router)
app.include_router(ml.router)


# Dashは WSGI アプリなので、ASGI に変換してマウントする。
# fastapi.middleware.wsgi.WSGIMiddleware は非推奨なので a2wsgi を使う。
#
# ★マウントの順番が重要★
# Starlette はルートを登録順に照合する。"/" は何にでも当たるので、
# 必ず /api・/docs・/dash より **後** にマウントすること。
# 先に置くとAPIもDashも全部フロントエンドに飲み込まれる。
dash_app = create_dash_app()
app.mount("/dash", WSGIMiddleware(dash_app.server))


# Next.js を静的書き出しした結果があれば、"/" で配信する (本番の単一コンテナ構成)。
# 無ければ開発中とみなして /docs へ送る。
if config.FRONTEND_DIR.is_dir():
    # html=True にすると /about → about/index.html を解決してくれる。
    # Next.js 側で trailingSlash: true にしてあるのはこのため
    app.mount(
        "/",
        StaticFiles(directory=config.FRONTEND_DIR, html=True),
        name="frontend",
    )
else:

    @app.get("/", include_in_schema=False)
    def root():
        """フロントエンドが無いときはAPIドキュメントへ送る。"""
        return RedirectResponse(url="/docs")
