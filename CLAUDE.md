# CLAUDE.md

AI エージェント (Claude Code 等) がこのリポジトリで作業するためのガイド。人間の開発者向けの説明は [README.md](README.md) を参照。

## プロジェクト概要

AWS 特化型 AI SRE。CloudWatch Alarm を起点に、メトリクス・ログ・CloudTrail を横断して調査し、**根拠付きの原因候補と対応案** を提示する Web アプリ。個人開発の MVP だが実業務での再利用を想定している。

- 現在のフェーズ: **Step 1 (ローカル画面 + 疑似 Incident)** の設計レビュー中
- 開発ステップ: Step 1 ローカル画面 → Step 2 AWS イベント取込 → Step 3 証拠収集 + AI 分析 → Step 4 承認付き復旧

## 進め方のルール

1. **設計書が先、実装が後。** 設計 (`docs/`) に書かれていない仕様を実装で決めない。仕様を変えるときは、同じ PR で先に `docs/` を更新する。
2. 迷ったら `docs/08-decisions.md` の決定事項に従う。新しい判断をしたら同ファイルに追記する。
3. 1 つの PR は 1 つの目的に絞る。PR 本文に「対応する設計書のセクション」を書く。
4. ユーザーへの説明・PR 本文・設計書は **日本語**。コード・識別子・コミットメッセージは英語。

## 設計書 (必ず参照)

設計書は `docs/` にあり、目次は `docs/README.md`。作業前に関係する設計書を読むこと。設計判断の記録は `docs/08-decisions.md`。

## 守るべき設計原則

- **Read-only。** AWS リソースを変更するコード・IAM 権限を追加しない (自システムの DynamoDB / S3 への書き込みを除く)。
- **原因候補には必ず証拠 ID を付ける。** 根拠が不足する場合は `conclusion = "inconclusive"` とし、推測で埋めない。
- **データソースはインターフェース越し。** ルートは `IncidentRepository` (Protocol) だけに依存する。boto3 を直接ルートから呼ばない。
- **Bedrock のモデル ID をコードに直書きしない。** `AISRE_BEDROCK_MODEL_ID` (設定) から読む。
- **AI 出力は固定 JSON スキーマ (`AnalysisOutput`) で検証してから保存する。**
- **データモデルの正は `backend/app/models.py`。** 変更したら `frontend/src/lib/types.ts` と `docs/03-data-model.md` も合わせて更新する。
- 秘密情報 (AWS 認証情報、アカウント ID 入りの設定) をコミットしない。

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
| 型チェック | `make typecheck` |
| すべてのチェック (PR 前に実行) | `make check` |

## コーディング規約

### Python (backend)

- Python 3.13、パッケージ管理は uv (`backend/pyproject.toml`)。
- ruff で lint + format (行長 100)。型ヒント必須。
- Pydantic v2 のモデルは `extra="forbid"`。
- 日時はタイムゾーン付き `datetime`。保存は UTC。
- テストは pytest。API は `fastapi.testclient` で検証する。

### TypeScript (frontend)

- TypeScript strict。`any` を使わない。
- データ取得は `src/lib/api.ts` に集約し、コンポーネントから直接 `fetch` しない。
- 表示用の日時は JST に変換する。
- ESLint + Prettier。

## 作業完了の定義

- `make check` が通る (Lint / 型チェック / テスト)
- 仕様変更がある場合は `docs/` を更新済み
- 画面変更がある場合はスクリーンショットを PR に添付
