import { SiteHeader } from "@/components/SiteHeader";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/**
 * プロジェクト紹介。
 *
 * ポートフォリオとして見られることを想定し、
 * **何を作ったかより「どう判断したか」**を書く。
 * 特に、分析で見つけた落とし穴とその扱いを説明する。
 */
export default function AboutPage() {
  return (
    <>
      <SiteHeader 現在のパス="/about" />

      <main className="mx-auto max-w-4xl px-5 py-8">
        <h1 className="mb-2 text-2xl font-bold text-ink">
          このプロジェクトについて
        </h1>
        <p className="mb-8 text-sm text-muted">
          レンタル事業の売上・顧客・商品・稼働を可視化する社内向けダッシュボード。
          データ分析力とアプリ実装力の両方を示すことを目的としたポートフォリオ作品です。
          扱っているのはダミーデータで、実在の企業・個人とは関係ありません。
        </p>

        {/* --- 構成 --- */}
        <Card className="mb-5">
          <CardHeader>
            <CardTitle>構成</CardTitle>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto rounded-md bg-gray-50 p-4 text-xs leading-relaxed">
{`Next.js (:3000)  ──▶  FastAPI (:8000)  ──▶  SQLite
                        ├─ /api/*   JSON API (34エンドポイント)
                        └─ /dash/*  Dash (a2wsgiでマウント)
                             ↑ 両方とも services/ を直接呼ぶ`}
            </pre>
            <p className="mt-3 text-sm leading-relaxed text-muted">
              集計ロジックは <code className="rounded bg-gray-100 px-1">services/</code>{" "}
              に集約し、FastAPIのルーターもDashのコールバックも同じ関数を呼びます。
              DashがHTTP経由で自分のプロセスのAPIを叩くことはしません。
              「同じ集計なのにDashとAPIで数字が違う」という事故を構造的に防ぐためです。
            </p>
          </CardContent>
        </Card>

        {/* --- 分析で見つけた落とし穴 --- */}
        <Card className="mb-5 border-l-4 border-l-accent">
          <CardHeader>
            <CardTitle>分析で見つけた落とし穴 (1) 集計粒度</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-muted">
            <p>
              元データの「契約金額合計」列は、契約単位の値が
              <strong className="text-ink">全明細行にコピーされた派生列</strong>
              でした。そのまま合計すると{" "}
              <strong className="text-ink">84.4億円</strong> となり、実際の{" "}
              <strong className="text-ink">20.1億円</strong> の 4.20倍 に膨らみます。
            </p>
            <p className="mt-2">
              この列はデータベースに保持していません。売上は常に
              「明細計 + 配送料」で算出します。明細計は明細ごとに独立、配送料は契約に1つで、
              どちらも<strong className="text-ink">加算可能な事実</strong>
              なので、どう絞り込んでも壊れません。
            </p>
            <p className="mt-2">
              金額式は一致率100%で検算済みです。この検算はテストとして残してあり、
              リファクタで数字が壊れないことを保証しています。
            </p>
          </CardContent>
        </Card>

        <Card className="mb-5 border-l-4 border-l-accent">
          <CardHeader>
            <CardTitle>分析で見つけた落とし穴 (2) 打ち切り</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-muted">
            <p>
              当初「契約期間が長いほど延長率が低い」(1ヶ月13.2% → 36ヶ月0.0%)
              と読み取り、「短期で借りて必要に応じて延ばす行動」と解釈していました。
              しかしこれは<strong className="text-ink">見かけの現象</strong>でした。
            </p>
            <p className="mt-2">
              36ヶ月契約は<strong className="text-ink">422件すべてが「契約中」</strong>
              で、データ期間内に1件も終わっていません。延長率0%は
              「延長しなかった」ではなく「まだ分からない」という意味です。
              結果が確定した契約 (返却済 + 延長) だけで見ると
              <strong className="text-ink">11〜14%でほぼ横ばい</strong>になり、
              契約期間との相関は消えます。
            </p>
            <p className="mt-2">
              そのため画面では延長率を必ず2つの母集団で並べて表示し、
              確定分が0件の区分は棒を描かずに「未確定」と注記しています。
            </p>
          </CardContent>
        </Card>

        {/* --- やらないと決めたこと --- */}
        <Card className="mb-5">
          <CardHeader>
            <CardTitle>やらないと決めたこと</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-muted">
            <ul className="list-disc space-y-2 pl-5">
              <li>
                <strong className="text-ink">延長予測 (二値分類)</strong> —
                ロジスティック回帰とRandomForestを時系列分割・class_weight調整の上で検証しましたが、
                ROC-AUCは約0.5 (コイン投げと同じ) でした。
                ダミーデータの延長ステータスがほぼランダムに割り当てられているためで、
                モデルやハイパーパラメータの問題ではありません。
                効かないモデルを画面に出すと「それらしい数字が出ているだけ」の誤解を生むため、実装していません。
              </li>
              <li>
                <strong className="text-ink">契約金額の回帰予測</strong> —
                金額は「数量 × 単価 × 期間」で式から決定的に決まるため、
                予測ではなく計算式の再現になりリークします。
              </li>
              <li>
                <strong className="text-ink">長期の需要予測</strong> —
                データが24ヶ月しかなく、季節性の学習には不足しています。
                過学習した予測線を出すのは誠実ではないと判断しました。
              </li>
            </ul>
            <p className="mt-3">
              実装したのは<strong className="text-ink">併売分析</strong>
              (アソシエーション分析) のみです。こちらは検証の結果、
              顧客区分によって明確に違う構造が見つかりました。
            </p>
          </CardContent>
        </Card>

        {/* --- 設計上の判断 --- */}
        <Card className="mb-5">
          <CardHeader>
            <CardTitle>設計上の判断</CardTitle>
          </CardHeader>
          <CardContent className="text-sm leading-relaxed text-muted">
            <ul className="list-disc space-y-2 pl-5">
              <li>
                <strong className="text-ink">売上には2つの基準がある</strong> —
                契約ベース (契約日に総額を全額計上・受注高) と
                按分ベース (契約期間の各月に配分・認識売上)。
                期間で絞らなければ合計は1円も違わず一致します。
                按分は83,335行に事前計算し、実行時に展開し直しません。
              </li>
              <li>
                <strong className="text-ink">配送料は契約単位の費目</strong> —
                商品やカテゴリには紐づかないため、カテゴリ別集計には含めず按分もしません。
                カテゴリで絞り込むと売上から配送料が外れるので、画面に注記を出しています。
              </li>
              <li>
                <strong className="text-ink">取り込みは必ず2段階</strong> —
                検証 (DBに触らない) → レポート確認 → 取り込み。
                構造の問題は拒否し、内容の問題は警告にとどめて判断を委ねます。
              </li>
              <li>
                <strong className="text-ink">レポートはネイティブ図表</strong> —
                画像を貼らずPowerPoint本来のグラフとして埋め込むため、
                受け取った人が編集できます (166KB / 約1秒で生成)。
              </li>
            </ul>
          </CardContent>
        </Card>

        {/* --- 技術 --- */}
        <Card>
          <CardHeader>
            <CardTitle>使っている技術</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-4 text-sm sm:grid-cols-2">
              <div>
                <div className="mb-1.5 text-xs font-semibold text-muted">
                  バックエンド
                </div>
                <ul className="space-y-1 text-ink">
                  <li>FastAPI / Uvicorn</li>
                  <li>Dash (a2wsgiでマウント) / Plotly</li>
                  <li>SQLite</li>
                  <li>pandas 3.0 / mlxtend</li>
                  <li>python-pptx</li>
                  <li>pytest (233件)</li>
                </ul>
              </div>
              <div>
                <div className="mb-1.5 text-xs font-semibold text-muted">
                  フロントエンド
                </div>
                <ul className="space-y-1 text-ink">
                  <li>Next.js (App Router)</li>
                  <li>React</li>
                  <li>TypeScript</li>
                  <li>Tailwind CSS</li>
                  <li>shadcn/ui 形式の部品</li>
                </ul>
              </div>
            </div>
          </CardContent>
        </Card>
      </main>
    </>
  );
}
