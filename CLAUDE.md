# CLAUDE.md

AI エージェント (Claude Code 等) がこのリポジトリで作業するためのガイド。人間の開発者向けの説明は [README.md](README.md) を参照。

## プロジェクト概要

AWS 特化型 AI SRE。CloudWatch Alarm を起点に、メトリクス・ログ・CloudTrail を横断して調査し、**根拠付きの原因候補と対応案** を提示する Web アプリ。個人開発の MVP だが実業務での再利用を想定している。

- 現在のフェーズ: **Step 1 (ローカル画面 + 疑似 Incident)** の設計レビュー中
- 開発ステップ: Step 1 ローカル画面 → Step 2 AWS イベント取込 → Step 3 証拠収集 + AI 分析 → Step 4 承認付き復旧

## 進め方のルール

1. **設計書が先、実装が後。** 設計 (`docs/`) に書かれていない仕様を実装で決めない。仕様を変えるときは、同じ PR で先に `docs/` を更新する。
2. 迷ったら `docs/decisions.md` の決定事項に従う。新しい判断をしたら同ファイルに追記する。
3. 1 つの PR は 1 つの目的に絞る。PR 本文に「対応する設計書のセクション」を書く。
4. ユーザーへの説明・PR 本文・設計書は **日本語**。コード・識別子・コミットメッセージは英語。
5. **設計書に書かれていない判断が必要になったら、推測で進めずに止まって確認する。** 確認できない場合は、PR 本文の「未決事項」に列挙する。
6. **正の定義:** 仕様の正は `docs/03-data-model.md`、コード上の型の正は `backend/app/models.py`。両者が食い違っていたら、どちらかに合わせて直さず、止まって確認する。
7. **公開リポジトリである。** 個人を特定できる情報 (氏名、メールアドレス、個人のアカウント名など) をコード・設計書・コミット・PR に書かない。
8. **PR のレビューはこのリポジトリのスキルで行う。** 文章は `doc-review`、設計書は `design-review`、実装は `impl-review` を使う。Claude Code 標準の `/code-review` は使わない。共通ルールは `.claude/review/common.md` にある。設計書や PR 本文を書くときも `doc-review` の基準に従う (一文は 60 文字以内が目安、一文一義)。
9. **実装 PR はテスト駆動開発 (TDD) で進める。** 実装の前に、設計書の受け入れ条件からテストを書く。手順は次のとおり。
   1. 受け入れ条件をテストケースに落とし、テストを書く。
   2. テストを実行し、**正しい理由で** 失敗することを確認する。失敗の原因は、import エラーなどではなく、アサーションであること。確認したら、テストだけをコミットする。
   3. テストが通る最小限の実装を書き、コミットする。**このときテストは変更しない。** どうしても変える場合は、理由を PR 本文に書く。
   4. テストが通る状態のまま整理 (リファクタリング) する。
   - PR 本文には、受け入れ条件とテストの対応を書く。
   - 設計書の受け入れ条件には、条件ごとに確認方法を付ける。確認方法は `[テスト]` `[静的チェック]` `[ビルド]` `[目視]` のいずれか。TDD でテストにするのは `[テスト]` の条件。

## 設計書 (必ず参照)

設計書は `docs/` にあり、目次は `docs/README.md`。設計判断の記録は `docs/decisions.md`。設計書はステップごとに、必要になる直前に追加する。

作業の種類ごとに読む設計書:

| 作業 | 読む設計書 |
|---|---|
| 目的・スコープの確認 | `docs/01-overview.md` |
| ディレクトリ・層構造の変更 | `docs/02-architecture.md` |
| データモデル・モックデータの変更 | `docs/03-data-model.md` |
| API の追加・変更 | `docs/04-api.md` |
| 画面の追加・変更 | `docs/05-ui.md` |
| AWS リソース・IAM・デプロイ (Step 2) | `docs/06-infrastructure.md` (Step 2 着手前に追加) |
| AI 分析・Bedrock (Step 3) | `docs/07-ai-analysis.md` (Step 3 着手前に追加) |

## 守るべき設計原則

- **Read-only。** AWS リソースを変更するコード・IAM 権限を追加しない (自システムの DynamoDB / S3 への書き込みを除く)。
- **原因候補には必ず証拠 ID を付ける。** 根拠が不足する場合は `conclusion = "inconclusive"` とし、推測で埋めない。
- **データソースはインターフェース越し。** ルートは `IncidentRepository` (Protocol) だけに依存する。boto3 を直接ルートから呼ばない。
- **Bedrock のモデル ID をコードに直書きしない。** `AISRE_BEDROCK_MODEL_ID` (設定) から読む。
- **AI 出力は固定 JSON スキーマ (`AnalysisOutput`) で検証してから保存する。**
- **データモデルの正は `backend/app/models.py`。** 変更したら `frontend/src/lib/types.ts` と `docs/03-data-model.md` も合わせて更新する。
- 秘密情報 (AWS 認証情報、アカウント ID 入りの設定) をコミットしない。

## AWS とシークレットの扱い

- **AWS アカウント固有の情報はハードコードしない。** アカウント ID、ARN、プロファイル名、リージョンなどは環境変数 (`AWS_PROFILE`, `AWS_REGION`, `AISRE_*`) や SAM パラメータ経由で参照する。設計書・テスト・モックデータの例では `123456789012` のようなダミー値を使う。
- エージェントが AWS を操作するときは、環境変数 `AWS_PROFILE` で指定された **Read-only のプロファイルのみ** を使う。本当の安全策はそのプロファイルの IAM 権限 (`ReadOnlyAccess` 相当) であり、`.claude/settings.json` の制限は補助にすぎない。
- `aws` コマンドと AWS 系 MCP ツールは毎回確認を求める設定にしている。`sam deploy` / `sam sync` / `sam delete` は禁止。デプロイは人が行う。
- **`.env` に秘密情報を書かない。** `.env` には `AISRE_DATA_SOURCE` のような非機密の設定のみを置く。認証情報は AWS プロファイル、アプリが使う秘密値は SSM Parameter Store を使う。
- エージェントは `.env` 系ファイルを読まない (`.env.example` を除く)。

## ディレクトリ構成

```
docs/       設計書
backend/    Python (FastAPI / Lambda)。app/ 配下に models, repositories, analysis
frontend/   Next.js (App Router, TypeScript)
infra/      AWS SAM テンプレート
```

## コマンド

Step 1 実装後に有効になる。ルートの `Makefile` から実行する。

| 目的 | コマンド |
|---|---|
| 依存関係のインストール | `make setup` |
| ローカル起動 (backend + frontend) | `make dev` |
| backend のみ起動 | `make backend-dev` (http://localhost:8000/docs) |
| frontend のみ起動 | `make frontend-dev` (http://localhost:3000) |
| Lint | `make lint` |
| フォーマット | `make format` |
| テスト | `make test` |
| 型チェック (mypy / tsc) | `make typecheck` |
| すべてのチェック (PR 前に実行) | `make check` |

## コーディング規約

### Python (backend)

- Python 3.13、パッケージ管理は uv (`backend/pyproject.toml`)。
- ruff で lint + format (行長 100)。型ヒント必須で、mypy で型チェックする。
- Pydantic v2 のモデルは `extra="forbid"`。
- 日時はタイムゾーン付き `datetime`。保存は UTC。
- テストは pytest。API は `fastapi.testclient` で検証する。

### TypeScript (frontend)

- TypeScript strict。`any` を使わない。
- データ取得は `src/lib/api.ts` に集約し、コンポーネントから直接 `fetch` しない。
- 表示用の日時は JST に変換する。
- ESLint + Prettier。

## 作業完了の定義

- (実装 PR のみ) `[テスト]` の受け入れ条件ごとに対応するテストがあり、テストのコミットが実装のコミットより先にある
- `make check` が通る (Lint / 型チェック / テスト)
- 仕様変更がある場合は `docs/` を更新済み
- 画面変更がある場合はスクリーンショットを PR に添付
