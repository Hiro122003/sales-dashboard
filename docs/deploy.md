# デプロイ手順

単一Dockerコンテナ・URLは1つ。FastAPI が Next.js の静的出力と Dash をまとめて配信する。

```
コンテナ (Python 1プロセス)
  /        Next.js の静的書き出し
  /dash/*  Dash
  /api/*   JSON API
  /docs    OpenAPI
```

**Node はビルド時にしか使わない。** 実行イメージは Python だけ。

---

## 前提となる方針

**データは永続化しない。** 付属のダミーデータをイメージに焼き込んでいる。
画面からアップロードした内容は一時的にだけ反映され、**コンテナを再起動すると初期状態に戻る**。

無料プランのディスクは揮発性なので、永続化するにはディスクの追加（有料）が必要になる。
ポートフォリオのデモとしては初期状態に戻る方が都合がよいため、この形にしている。

---

## ローカルでの確認

```bash
docker build -t rental-dashboard:latest .
```

```bash
docker run --rm -p 8080:8000 rental-dashboard:latest
```

http://localhost:8080 を開く。

ビルド時に `load_excel.py` が走るので、**検算に通らなければイメージは作られない**。
数字が壊れた状態でデプロイされることはない。

---

## Render へのデプロイ

### 1. GitHub に push しておく

Render は GitHub リポジトリを見てビルドする。

### 2. Render でサービスを作る

https://dashboard.render.com → **New +** → **Web Service**

- リポジトリ: `Hiro122003/sales-dashboard` を選ぶ
- **Language / Runtime: `Docker`** ← ここを間違えやすい
- Branch: `main`
- Region: `Singapore`（日本から一番近い）
- Instance Type: `Free`

`render.yaml` を置いてあるので、**Blueprint** として取り込む方法でもよい
（New + → Blueprint → リポジトリを選ぶ）。この場合は設定が自動で入る。

### 3. 設定

| 項目 | 値 |
|---|---|
| Dockerfile Path | `./Dockerfile` |
| Health Check Path | `/api/health` |
| Auto-Deploy | 有効（main への push で自動デプロイ） |

**ポートの設定は不要。** Render が環境変数 `PORT` を渡してくるので、
Dockerfile の `CMD` がそれを読んで待ち受ける。

### 4. デプロイ

初回は10〜15分かかる（pandas / scipy / scikit-learn のインストールが重い）。
完了すると `https://rental-dashboard-xxxx.onrender.com` のようなURLが発行される。

---

## 無料プランの制約

**15分アクセスが無いとスリープする。** 次の1回目のアクセスに30〜60秒かかる。

ポートフォリオとして「リンクを1回クリックしてもらう」用途では、この待ち時間が問題になりうる。
気になる場合の選択肢:

| 対策 | 内容 |
|---|---|
| 有料プラン | Render の Starter（月$7〜）でスリープしなくなる |
| Google Cloud Run | 無料枠内で動き冷起動も速い。ただしカード登録が必要 |
| 割り切る | READMEに「初回は起動に少し時間がかかります」と書いておく |

---

## デプロイ後の確認

| URL | 期待 |
|---|---|
| `/` | KPIカード（総売上 20.10億円） |
| `/dash/revenue` | 売上サマリー |
| `/dash/ml` | 併売分析 |
| `/api/health` | `{"status":"ok","contract_count":8182}` |
| `/api/report/pptx` | PowerPointがダウンロードされる |
| `/docs` | OpenAPI |

`/upload` からの取り込みも動くが、**再起動で初期状態に戻る**点に注意。

---

## うまくいかないとき

| 症状 | 原因 |
|---|---|
| ビルドが `load_excel.py` で失敗 | Excelの列名などが変わっている。検算が守っている |
| デプロイは成功するが502 | 待ち受けが `0.0.0.0` と `$PORT` になっているか確認 |
| `/` は出るが `/api` が404 | `main.py` のマウント順（`/` は最後）を確認 |
| 画面は出るがグラフが出ない | ブラウザの開発者ツールで `/dash/_dash-update-component` を確認 |
