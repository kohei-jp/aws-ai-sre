# CLAUDE.md

AI エージェント (Claude Code 等) 向けのガイド。リポジトリを読んでも分からないことと、毎回守るルールだけを書く。製品の説明は [README.md](README.md)、設計は [docs/README.md](docs/README.md) にある。

現在のフェーズは **Step 1 (ローカル画面 + 疑似 Incident)** の実装中。`frontend/` `infra/` はまだない。

## 進め方のルール

1. **設計書が先、実装が後。** `docs/` に書かれていない仕様を実装で決めない。仕様を変えるときは、同じ PR で先に `docs/` を更新する。
2. 迷ったら `docs/decisions.md` の決定事項に従う。新しい判断をしたら同ファイルに追記する。
3. **設計書に書かれていない判断が必要になったら、推測で進めずに止まって確認する。** 確認できない場合は、PR 本文の「未決事項」に列挙する。
4. **仕様の正は `docs/03-data-model.md`、コード上の型の正は `backend/app/models.py`。** 食い違っていたら、どちらかに合わせて直さず、止まって確認する。
5. 1 つの PR は 1 つの目的に絞る。PR 本文に「対応する設計書のセクション」を書く。
6. ユーザーへの説明・PR 本文・設計書は **日本語**。コード・識別子・コミットメッセージは英語。コミットメッセージに `Co-Authored-By` と `Claude-Session` の行を付けない。
7. **公開リポジトリである。** 個人を特定できる情報 (氏名、メールアドレス、個人のアカウント名など) をコード・設計書・コミット・PR に書かない。
8. **PR のレビューはこのリポジトリのスキルで行う。** 文章は `doc-review`、設計書は `design-review`、実装は `impl-review` を使う。Claude Code 標準の `/code-review` は使わない。設計書や PR 本文を書くときも `doc-review` の基準に従う。
9. **実装 PR はテスト駆動開発 (TDD) で進める。** 手順は `tdd` スキルに従う。テストのコミットを、実装のコミットより先に置く。
10. ブランチ名は `feature/` `fix/` `hotfix/` `docs/` `chore/` のいずれかに、英小文字とハイフンの説明を付ける。

作業の前に、`docs/README.md` の目次から関係する設計書を選んで読む。Step 2 と Step 3 の設計書は、着手前に追加する。

## 守るべき設計原則

- **Read-only。** AWS リソースを変更するコード・IAM 権限を追加しない (自システムの DynamoDB / S3 への書き込みを除く)。
- **原因候補には必ず証拠 ID を付ける。** 根拠が不足する場合は `conclusion = "inconclusive"` とし、推測で埋めない。
- **Bedrock のモデル ID をコードに直書きしない。** `AISRE_BEDROCK_MODEL_ID` (設定) から読む。

backend・frontend・設計書に固有のルールは `.claude/rules/` にある。編集や新規作成の前に、該当するルールを Read で読む。自動の読み込みは、新しいファイルでは書いた後になり、`cat` では行われないため。

## AWS とシークレットの扱い

- **AWS アカウント固有の情報はハードコードしない。** アカウント ID、ARN、プロファイル名、リージョンなどは、環境変数 (`AWS_PROFILE`, `AWS_REGION`, `AISRE_*`) や SAM パラメータで渡す。例には `123456789012` のようなダミー値を使う。
- エージェントが AWS を操作するときは、`AWS_PROFILE` で指定された **Read-only のプロファイルのみ** を使う。本当の安全策はそのプロファイルの IAM 権限であり、`.claude/settings.json` の制限は補助にすぎない。
- デプロイ (`sam deploy` など) は人が行う。
- **秘密情報をコミットしない。** `.env` にも書かない。認証情報は AWS プロファイル、アプリが使う秘密値は SSM Parameter Store を使う。
- エージェントは `.env` 系ファイルを読まない (`.env.example` を除く)。

## コマンド

ルートの `Makefile` から実行する。`frontend/` を追加するまで、frontend の処理は飛ばされる。`make dev` は、API と画面を追加するまで失敗する。

| 目的 | コマンド |
|---|---|
| 依存関係のインストール | `make setup` |
| すべてのチェック (PR 前に実行) | `make check` |
| 個別のチェック | `make lint` / `make typecheck` / `make test` |
| フォーマット | `make format` |
| backend のテストを 1 ファイルだけ実行 | `cd backend && uv run pytest tests/<ファイル名>` |
| ローカル起動 | `make dev` (backend は 8000 番、frontend は 3000 番) |

## 作業完了の定義

- (`backend/` か `frontend/` を変更する PR) `make check` が通る。実行したコマンドと結果を PR 本文に書く。
- (実装 PR のみ) `[テスト]` の受け入れ条件ごとに対応するテストがある。
- 仕様変更がある場合は `docs/` を更新済み。
- 画面変更がある場合はスクリーンショットを PR に添付。
