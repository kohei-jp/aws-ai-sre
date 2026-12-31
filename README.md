# AWS AI SRE

障害が起きたとき、AWS 上の情報を横断して原因を調べ、**根拠と対応案をエンジニアに提示する** AI 運用支援プラットフォームです。その調査プロセスを標準化することを目指します。

- 個人開発・学習用の MVP (AWS 1 アカウント / 東京リージョン / Read-only から開始)
- プロダクト構想の原本: [docs/concept/product-concept-v1.2.html](docs/concept/product-concept-v1.2.html) (Draft 1.2)

> 現在は **Step 1 (ローカル画面 + 疑似 Incident) の実装が終わった段階** です。Step 2 (アラームの取込、通知、認証、デプロイ) は、設計が終わり、実装を進めています。

## 何を作るか

CloudWatch などの AWS 運用データを AI が横断的に調査し、障害原因と対応案を根拠付きで提示するシステムです。

| | 内容 |
|---|---|
| 01 障害を受け取る | CloudWatch Alarm を起点に調査を開始 |
| 02 原因を調べる | ログ・メトリクス・変更履歴を照合 |
| 03 対応を提案する | 原因の根拠と推奨手順を画面に表示 |

**目指す体験:** 「何が起きた？」「なぜ起きた？」「何を確認・対応すべき？」を、複数の AWS 画面を行き来せずに把握できる。

| 入力: AWS の運用情報 | 出力: 調査レポート |
|---|---|
| CloudWatch Logs / Metrics、CloudTrail、AWS 構成情報 | 原因候補、根拠データ、影響範囲、対応案 |

## どう動くか

```
① 障害検知            ② 情報収集                ③ AI 分析               ④ 結果表示
CloudWatch Alarm  →  ログ・メトリクス・変更履歴  →  原因仮説と証拠を照合  →  原因・影響・対応案
```

画面に表示するイメージ:

> **Incident #INC-001 | ALB 5xx 増加** (調査完了)
> - 原因候補: 直近のアプリケーションデプロイによるエラー増加
> - 根拠: デプロイ直後に 5xx が増加 / 対象タスクのエラーログを検出
> - 推奨対応: 直近デプロイの差分確認。必要に応じてロールバックを検討
>
> ※表示例。実際の原因を断定するものではありません。

**重要:** AI の回答だけを表示するのではなく、結論の根拠となったログ・メトリクス・イベントを必ず辿れるようにします。

## どう実現するか

```
AWS 環境 (CloudWatch / CloudTrail / リソース情報)
   │ 障害イベント・調査データ
   ▼
EventBridge (Alarm イベント受信) → Lambda (収集・整形・連携) → DynamoDB / S3 (Incident・証拠保存)
   │ 調査依頼
   ▼
Amazon Bedrock (仮説・証拠・対応案)
   │ 分析結果
   ▼
API Gateway / Lambda (API) → Web UI (Next.js)

将来拡張: 人の承認 (Policy / Approval) → Runbook 実行 (限定された復旧操作)
```

初期は調査・分析・表示まで。復旧操作は後続フェーズです。

| 領域 | 担当 |
|---|---|
| 監視・イベント | AWS 標準機能 (CloudWatch / EventBridge) |
| 情報収集・保存 | Lambda / DynamoDB / S3 |
| 原因分析 | Amazon Bedrock + 調査ロジック |
| 利用者向け画面 | Next.js |

**開発方針:** 監視基盤を自作するのではなく AWS 標準機能を活用し、「AWS 情報を関連付けて調査する部分」に開発を集中します。

### 技術スタック

| 領域 | 技術 |
|---|---|
| 画面 | Next.js (TypeScript) |
| API | Python / FastAPI (AWS では Lambda + API Gateway、Mangum 経由) |
| 保存 | DynamoDB / S3 (Step 2 以降) |
| AI 分析 | Amazon Bedrock (Step 3 以降、モデル ID は設定で指定) |
| IaC | AWS SAM (CloudFormation) |

詳しくは設計書 (`docs/`、順次追加) を参照してください。

## 最初に作る範囲 (MVP)

| MVP に含める | 初期対象外 (後で作る) |
|---|---|
| CloudWatch Alarm の受信 | 複数 AWS アカウント対応 |
| アラームのメール通知 (Amazon SNS) | 自動復旧・AWS リソース変更 |
| 関連メトリクス・ログ・CloudTrail の取得 | Slack / PagerDuty 等との連携 |
| AI による原因候補と根拠の提示 | 全 AWS サービスへの対応 |
| Incident 一覧・詳細画面 | 高度なナレッジ検索 |
| 調査結果の保存 | |

### 最初の障害シナリオ

構想では次の 2 つを候補とし、最初は 1 シナリオに絞って調査から画面表示までを完成させます。本リポジトリでは **ALB 5xx 増加** から始めます。

| シナリオ | 照合する情報 |
|---|---|
| **ALB 5xx 増加 (採用)** | 5xx、ターゲット状態、アプリログ、デプロイ履歴 |
| EC2 CPU 高騰 | CPU メトリクス、関連ログ、直近の変更 |

## 安全性の考え方

| 原則 | 内容 |
|---|---|
| Read-only から開始 | 初期は AWS の参照権限のみ。AI から変更操作はできない |
| 根拠をセットで表示 | 原因候補に参照元データを紐づけ、断定できない場合は「不明」とする |
| 復旧は人が承認 | 将来の実行機能も、許可済み Runbook + 人の承認を必須にする |

将来の復旧フロー: AI が提案 (Runbook 候補) → ポリシー確認 (対象・操作を検証) → 人が承認 (実行内容を確認) → 限定実行 (結果を再確認)

## 開発ステップ

| Step | 内容 | 状態 |
|---|---|---|
| 1 | ローカル画面 + 疑似 Incident | 実装済み |
| 2 | AWS イベント自動取込 + メール通知 | 未着手 |
| 3 | 証拠収集 + AI 分析 | 未着手 |
| 4 | 承認付き復旧機能 | MVP 対象外 |

このプロジェクトで最初に完成させるもの: 「CloudWatch Alarm を受け取り、関連データを集め、AI が根拠付きの原因候補を提示する Web アプリ」。

## ランニングコストの目安

| 項目 | 金額 |
|---|---|
| 月額試算 (障害分析 30 件/月) | 約 200〜400 円 |
| 推奨予算 (通常の開発・検証用) | 1,000 円 |
| 月額上限目安 (利用量増加への余裕) | 2,000 円 |

前提: AWS 1 アカウント・東京リージョン、Lambda 中心、Bedrock は 1 分析あたり入力 30,000 / 出力 5,000 トークンを 1 回利用。監視対象側の既存 CloudWatch Logs 料金、NAT Gateway、常時稼働 ECS 等は含まない。実額はログ量・モデル・無料枠・為替等で変動します。

## 位置づけ (Datadog Bits AI・AWS 標準機能との関係)

- ベンチマークは Datadog Bits AI。アラート起点の調査、仮説検証、根拠提示、復旧後の検証という考え方を参考にします。
- AWS CloudWatch investigations も類似の調査機能を提供するため、単なるログ要約は独自価値にしません。
- **差別化領域:** AWS 構成・変更履歴・依存関係の相関、組織固有 Runbook、調査プロセスの標準化。

主な AWS サービス: CloudWatch / CloudTrail / EventBridge / Lambda / Amazon Bedrock / DynamoDB / S3 / API Gateway

## リポジトリ構成

```
.
├── CLAUDE.md      # AI エージェント向け開発ガイド
├── docs/          # 設計書                          ※順次追加
│   └── concept/   # プロダクト構想 (原本 HTML)
├── backend/       # Python (FastAPI / Lambda)
├── frontend/      # Next.js
└── infra/         # AWS SAM テンプレート (Step 2 で追加)、ローカル用の AWS Emulator
```

## 必要なツール

| ツール | バージョン | 用途 |
|---|---|---|
| Node.js | 22 以上 | frontend |
| Python | 3.13 | backend |
| [uv](https://docs.astral.sh/uv/) | 最新 | Python のパッケージ管理 |
| AWS SAM CLI | 最新 | Step 2 以降のデプロイ |
| AWS CLI | v2 | Step 2 以降 |
| Docker | 最新 | DynamoDB を使うローカルの動作確認 (任意) |

## セットアップとローカル起動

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

### DynamoDB を使って動かす

AWS にデプロイせずに、DynamoDB への保存と読み取りを確かめられます。AWS 公式の [AWS Emulator](https://docs.aws.amazon.com/emulator/latest/userguide/what-is-service.html) を Docker で動かします。AWS アカウントは不要で、費用もかかりません。

```bash
make dev-emulator    # エミュレーターを起動し、疑似 Incident を入れてから、backend と frontend を起動
make emulator-down   # エミュレーターを止める (データも消える)
```

- 初回は、約 300MB のダウンロードとイメージの作成に数分かかります。
- Ctrl+C で止まるのは backend と frontend だけです。エミュレーターは `make emulator-down` で止めます。
- 手元の AWS の認証情報は使いません。実際の AWS には接続しません。
- エミュレーターは、証明書と仮の認証情報を `~/.aws/emulator/` に作ります。
- エミュレーターを新しい版にするときは、`docker compose -f infra/emulator/compose.yaml build --pull --no-cache` を実行します。

### 主な環境変数 (backend)

| 変数 | 既定値 | 説明 |
|---|---|---|
| `AISRE_DATA_SOURCE` | `mock` | `mock` / `dynamodb` (Step 2) |
| `AISRE_INCIDENTS_TABLE_NAME` | なし | DynamoDB のテーブル名。`AISRE_DATA_SOURCE` が `dynamodb` のとき必須 |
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

- エージェントへの共通の指示は [CLAUDE.md](CLAUDE.md) にまとめています。
- backend・frontend・設計書に固有のルールは `.claude/rules/` にあります。該当するファイルを扱うときだけ読み込まれます。
- 実装とレビューの手順は `.claude/skills/` にあります。
- 個人用の指示は `CLAUDE.local.md` に書きます (Git の管理対象外)。
- **設計書 (`docs/`) → 実装** の順で進めます。仕様を変えるときは、まず設計書を更新します。
- `.claude/settings.json` で、テスト・Lint 等は確認なしで実行でき、`aws` コマンドと `git push` は毎回確認、デプロイ・強制 push・`.env` の読み取りは禁止にしています。
- `.githooks/pre-commit` が、コミットする内容を調べます。メールアドレス・AWS アカウント ID・アクセスキーがあれば、コミットを止めます。
  - Claude Code では、セッションの開始時に自動で有効になります。
  - 人がコミットする場合は、`make hooks` を一度実行してください (`make setup` でも有効になります)。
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
