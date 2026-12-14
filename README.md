# AWS AI SRE

AWS 上の障害を、CloudWatch のメトリクス・ログ・CloudTrail を横断して AI が調査し、**根拠付きの原因候補と対応案** を提示する Web アプリです (個人開発・学習用 MVP)。

> 現在は **Step 1 (ローカル画面 + 疑似 Incident) の設計段階** です。設計書のレビュー後に実装します。

## 目指す体験

「何が起きた？」「なぜ起きた？」「何を確認・対応すべき？」を、複数の AWS 画面を行き来せずに把握できる。

```
CloudWatch Alarm → 情報収集 (ログ・メトリクス・変更履歴) → AI 分析 (原因候補と根拠) → 画面表示
```

## 構成

| 領域 | 技術 |
|---|---|
| 画面 | Next.js (TypeScript) |
| API | Python / FastAPI (AWS では Lambda + API Gateway、Mangum 経由) |
| 保存 | DynamoDB / S3 (Step 2 以降) |
| AI 分析 | Amazon Bedrock (Step 3 以降、モデルは設定で指定) |
| IaC | AWS SAM (CloudFormation) |

詳しくは設計書 (`docs/`、順次追加) を参照してください。

## 開発ステップ

| Step | 内容 | 状態 |
|---|---|---|
| 1 | ローカル画面 + 疑似 Incident | 設計レビュー中 |
| 2 | AWS イベント自動取込 | 未着手 |
| 3 | 証拠収集 + AI 分析 | 未着手 |
| 4 | 承認付き復旧機能 | MVP 対象外 |

## リポジトリ構成

```
.
├── CLAUDE.md      # AI エージェント向け開発ガイド
├── docs/          # 設計書                          ※順次追加
├── backend/       # Python (FastAPI / Lambda)        ※Step 1 で追加
├── frontend/      # Next.js                          ※Step 1 で追加
└── infra/         # AWS SAM テンプレート             ※Step 1 で骨組みを追加
```

## 必要なツール

| ツール | バージョン | 用途 |
|---|---|---|
| Node.js | 22 以上 | frontend |
| Python | 3.13 | backend |
| [uv](https://docs.astral.sh/uv/) | 最新 | Python のパッケージ管理 |
| AWS SAM CLI | 最新 | Step 2 以降のデプロイ |
| AWS CLI | v2 | Step 2 以降 |

## セットアップとローカル起動

Step 1 の実装後に以下の手順で動くようになります。

```bash
git clone https://github.com/kohei-jp/aws-ai-sre.git
cd aws-ai-sre
make setup      # backend (uv sync) と frontend (npm install)
make dev        # backend: http://localhost:8000  frontend: http://localhost:3000
```

個別に起動する場合:

```bash
# backend
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --port 8000   # API ドキュメント: http://localhost:8000/docs

# frontend
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

### 主な環境変数 (backend)

| 変数 | 既定値 | 説明 |
|---|---|---|
| `AISRE_DATA_SOURCE` | `mock` | `mock` / `dynamodb` (Step 2) |
| `AISRE_BEDROCK_MODEL_ID` | `anthropic.claude-opus-5-5` | Step 3 で使う Bedrock モデル ID |
| `AISRE_BEDROCK_REGION` | `ap-northeast-1` | |
| `AISRE_CORS_ORIGINS` | `http://localhost:3000` | |

全量は設計書 `docs/06-infrastructure.md` を参照。

## テスト・Lint

```bash
make check   # lint + 型チェック + テスト (PR 前に実行)
```

## AWS へのデプロイ (Step 2 以降)

AWS アカウント固有の情報 (アカウント ID、プロファイル名など) はリポジトリに書かず、環境変数で渡します。

```bash
export AWS_PROFILE=<デプロイ用プロファイル>
export AWS_REGION=ap-northeast-1
cd infra
sam build
sam deploy --guided
```

デプロイは人が行います (エージェントには `sam deploy` を禁止しています)。

## AI 駆動開発

このリポジトリは Claude Code などの AI エージェントと一緒に開発することを前提にしています。

- エージェントへの指示・規約は [CLAUDE.md](CLAUDE.md) にまとめています。
- **設計書 (`docs/`) → 実装** の順で進めます。仕様を変えるときは、まず設計書を更新します。
- `.claude/settings.json` で、テスト・Lint 等は確認なしで実行でき、`aws` コマンドと `git push` は毎回確認、デプロイ・強制 push・`.env` の読み取りは禁止にしています。
- エージェントに AWS を触らせる場合は、Read-only の IAM 権限だけを持つプロファイルを `AWS_PROFILE` で指定してください。
- PR は [テンプレート](.github/pull_request_template.md) に沿って、対応する設計書のセクションを書いてください。

依頼の例:

```
docs/03-data-model.md と docs/04-api.md に沿って Step 1 の backend を実装して。完了したら make check を通して PR を作って。
```

## 安全性の方針

- AWS には **Read-only** でアクセスし、AI から AWS リソースを変更する操作はしません。
- 原因候補には必ず根拠 (ログ・メトリクス・イベント) を紐づけ、断定できない場合は「不明」と表示します。
- 将来の復旧機能も、許可済み Runbook + 人の承認を必須にします。
