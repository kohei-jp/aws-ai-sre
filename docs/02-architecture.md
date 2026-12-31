# 02. アーキテクチャ

## 全体構成 (MVP 完成形: Step 3)

AWS リソースの詳細と IAM は [06. インフラ](06-infrastructure.md) で定める。

```mermaid
flowchart LR
  subgraph AWS["AWS (ap-northeast-1)"]
    CWA[CloudWatch Alarm] -->|state change| EB[EventBridge]
    CWA -->|アラームアクション| SNS[Amazon SNS]
    EB --> ING[Lambda: ingest]
    ING --> DDB[(DynamoDB: incidents)]
    ING -->|調査依頼 SQS 経由| INV[Lambda: investigate]
    INV -->|Read-only| SRC[CloudWatch Metrics / Logs / CloudTrail / ELBv2・ECS Describe]
    INV --> BR[Amazon Bedrock]
    INV --> DDB
    INV --> S3[(S3: 証拠の生データ)]
    APIGW[API Gateway HTTP API] --> API[Lambda: api FastAPI + Mangum]
    API --> DDB
  end
  SNS -->|メール| ONCALL[オンコールエンジニア]
  CF[CloudFront + S3: Next.js 静的ファイル] -.配信.-> UI[ブラウザ]
  UI -->|ログイン| COG[Cognito]
  UI --> APIGW
```

| 領域 | 担当 |
|---|---|
| 監視・イベント | CloudWatch Alarm / EventBridge (AWS 標準機能) |
| 通知 | Amazon SNS のメール通知 (AWS 標準機能) |
| 取込・証拠収集 | Lambda (Python) |
| 保存 | DynamoDB (Incident 本体)、S3 (大きな証拠の生データ) |
| 原因分析 | Amazon Bedrock + 調査ロジック (Python) |
| API | API Gateway HTTP API + Lambda (FastAPI + Mangum) |
| 画面 | Next.js (TypeScript) |

## Step ごとの構成

### Step 1: ローカル

```mermaid
flowchart LR
  UI["Next.js (localhost:3000)"] -->|HTTP JSON| API["FastAPI (localhost:8000)"]
  API --> REPO[IncidentRepository]
  REPO --> MOCK[(mock_incidents.json)]
```

- AWS には一切接続しない。
- API は Step 2 以降そのまま Lambda で動くよう、FastAPI アプリを Mangum でラップできる形にしておく。

### Step 2: AWS イベント取込

- SAM で API Lambda / ingest Lambda / DynamoDB / EventBridge ルールをデプロイ。
- `AISRE_DATA_SOURCE=dynamodb` で API のデータソースを切り替える。
- ingest は Alarm イベントから Incident を作成する。初期値は `status=open` とする。`analysis.status` は、ALB 5xx なら `pending`、それ以外は `not_supported` とする。
- 同じアラームの対応中の Incident があれば、`timeline` に追記する。条件は [06. インフラ](06-infrastructure.md#重複と再発) に従う。
- Step 2 の ingest は、証拠の収集と分析を行わない。

#### メール通知

- CloudWatch Alarm から SNS に直接送り、SNS がメールを届ける。Lambda は経由しない。本システムが止まっても、通知を届けるためである。
- SNS のトピックは SAM で作る。送信先のメールアドレスは SAM パラメータで渡し、リポジトリに書かない。
- 監視対象のアラームに SNS を設定する作業は、人が行う。本システムは既存のアラームを変更しない。
- メールの本文は SNS の標準の形式とする。分析の結果は載せない。
- 発火と復旧の両方で通知する ([06. インフラ](06-infrastructure.md#メール通知))。

### Step 3: 証拠収集 + AI 分析

- investigate Lambda がシナリオ別のコレクタで証拠 (Evidence) を集め、Bedrock に渡して原因候補・対応案を生成する。
- Bedrock の出力は固定 JSON スキーマで検証してから保存する (詳細は Step 3 着手前に `07-ai-analysis.md` で定める)。

## バックエンドの層構造

```
backend/app/
  main.py            # FastAPI ルーティング + Lambda handler (Mangum)
  config.py          # 環境変数 (AISRE_*) の読み込み
  errors.py          # API のエラー形式と、例外からの変換
  models.py          # データモデル (Pydantic) ※唯一の正
  repositories/      # IncidentRepository (Protocol) と実装 (mock / dynamodb)
  ingest/            # Step 2: アラームのイベントから Incident を作る Lambda
  collectors/        # Step 3: シナリオ別の証拠収集 (CloudWatch, CloudTrail, ELBv2 ...)
  analysis/          # Step 3: Analyzer (Protocol)、Bedrock 実装、出力スキーマ
  data/              # モックデータ
```

- ルート (API) は `IncidentRepository` インターフェースにのみ依存し、実装は `AISRE_DATA_SOURCE` で選ぶ。
- 証拠収集 (collectors) と AI 分析 (analysis) も同様に Protocol 越しに使い、テストではモックに差し替える。

## フロントエンド構成

```
frontend/src/
  app/
    page.tsx                    # / → /incidents へリダイレクト
    incidents/page.tsx          # Incident 一覧
    incidents/detail/page.tsx   # Incident 詳細 (?id=... で指定)
    auth/callback/page.tsx      # ログインの戻り先 (Step 2)
  components/                   # 表示部品 (ステータスバッジ、証拠カード、メトリクスグラフ等)
  lib/api.ts                    # API クライアント (API_BASE_URL)
  lib/auth.ts                   # ログインとトークンの管理 (Step 2)
  lib/api-types.gen.ts          # OpenAPI から自動生成 (手で編集しない)
  lib/types.ts                  # 生成型に画面で使う名前を付けて再エクスポート
  lib/format.ts                 # 日時や数値の表示形式
  lib/labels.ts                 # 列挙値の表示名
  lib/incident-url.ts           # 画面の URL の組み立てと読み取り
  lib/use-resource.ts           # 取得、更新、失敗の状態の管理
  test/                         # テスト用の部品 (fetch の差し替え、データ)
```

- **静的エクスポート (`output: "export"`) で S3 + CloudFront から配信する** ([decisions.md](decisions.md) D-13)。そのためデータはブラウザ側 (Client Component) で `src/lib/api.ts` 経由で取得し、Server Components でのデータ取得や API Routes は使わない。
- 静的エクスポートでは事前に ID が分からない動的ルート (`[id]`) を使えないため、詳細画面はクエリパラメータ (`/incidents/detail?id=...`) で指定する。
- 型は backend の OpenAPI (`/openapi.json`) から openapi-typescript で生成し、backend とのずれを防ぐ ([decisions.md](decisions.md) D-11)。

## 設定 (環境変数)

環境ごとに変わる値はすべて環境変数で渡す。プレフィックスは `AISRE_`。AWS の認証情報・アカウントは標準の `AWS_PROFILE` / `AWS_REGION` を使う。

| 変数 | Step | 説明 |
|---|---|---|
| `AISRE_DATA_SOURCE` | 1 | `mock` / `dynamodb` |
| `AISRE_CORS_ORIGINS` | 1 | 許可するフロントエンドのオリジン |
| `NEXT_PUBLIC_API_BASE_URL` (frontend) | 1 | API のベース URL (ビルド時に埋め込まれるため秘密値は入れない) |
| `AISRE_INCIDENTS_TABLE_NAME` | 2 | DynamoDB テーブル名 |
| `NEXT_PUBLIC_COGNITO_ISSUER` (frontend) | 2 | トークンの発行元の URL。Cognito の 3 つがすべて空なら、ログインを求めない |
| `NEXT_PUBLIC_COGNITO_DOMAIN` (frontend) | 2 | ログイン画面の URL |
| `NEXT_PUBLIC_COGNITO_CLIENT_ID` (frontend) | 2 | Cognito のアプリクライアント ID |
| `AISRE_BEDROCK_MODEL_ID` | 3 | Bedrock のモデル ID |
| `AISRE_BEDROCK_REGION` | 3 | Bedrock のリージョン |

## リポジトリ構成

```
aws-ai-sre/
  CLAUDE.md        # AI エージェント向けの開発ガイド
  README.md        # セットアップと使い方
  docs/            # 設計書 (concept/ に構想の原本)
  frontend/        # Next.js (TypeScript)
  backend/         # Python (FastAPI / Lambda)
  infra/           # AWS SAM テンプレート、ローカル用の AWS Emulator
```

## 受け入れ条件

各条件の先頭に確認方法を示す。

- [ ] [静的チェック] backend のルート (API) が `IncidentRepository` 以外のデータアクセス手段 (boto3 やファイル読み込み) を直接使っていない
- [ ] [テスト] `AISRE_DATA_SOURCE` の値だけで、リポジトリの実装が切り替わる
- [ ] [テスト] 同じ FastAPI アプリが、ローカル (uvicorn) と Lambda (Mangum の handler) の両方から起動できる
- [ ] [静的チェック] frontend のデータ取得が `src/lib/api.ts` に集約されている
- [ ] [ビルド] frontend が静的エクスポート (`next build` で `out/` を生成) でビルドできる
- [ ] [目視] ディレクトリ構成が本書と一致している (変える場合は本書を先に更新する)
- [ ] [静的チェック] 環境ごとに変わる値がすべて環境変数から読まれている
