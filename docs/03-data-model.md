# 03. データモデル

本書は Incident のデータモデルを定める。Incident は「1 件の障害調査」を表す。

- 仕様の正は本書とする。コード上の型の正は `backend/app/models.py` (Pydantic) とする。
- 両者が食い違ったら、どちらかに合わせて直さず、止まって確認する ([decisions.md](decisions.md) D-9)。
- フロントエンドの型は、API の OpenAPI から生成する (D-11)。

## 全体像

```mermaid
erDiagram
  Incident ||--|| AlarmTrigger : trigger
  Incident ||--|| Impact : impact
  Incident ||--|| InvestigationWindow : investigation_window
  Incident ||--o{ TimelineEvent : timeline
  Incident ||--o{ Evidence : evidence
  Incident ||--|| Analysis : analysis
  Analysis ||--o{ CauseCandidate : cause_candidates
  Analysis ||--o{ RecommendedAction : recommended_actions
  Incident ||--|| Feedback : feedback
  CauseCandidate }o--o{ Evidence : evidence_ids
  RecommendedAction }o--o{ CauseCandidate : related_cause_ids
```

設計上のポイントは次の 4 つ。

1. **原因候補は必ず証拠 ID を参照する。** 存在しない ID の参照は検証エラーにする。
2. **Incident の状態と、分析の状態を分ける。** 分析が失敗しても、Incident は対応中のまま扱える。
3. **証拠はコードが集め、Incident 直下に置く。** AI の出力 (原因候補・推奨対応) は `analysis` の中に置く。
4. **後から変えにくいものは Step 1 から持つ。** ID の形式、スキーマのバージョン、楽観ロック用の `version` が該当する。

## 共通のルール

| 項目 | ルール |
|---|---|
| フィールド名 | snake_case |
| 日時 | ISO 8601 のタイムゾーン付き文字列。保存は UTC。画面では JST で表示する |
| ID | ULID (26 文字)。時刻順に並び、採番に DB のカウンタが要らない |
| 未知のフィールド | 受け付けない (Pydantic の `extra="forbid"`) |
| AWS アカウント情報 | 例ではダミー値 (`123456789012`) を使う |

## Incident

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `id` | string (ULID) | ○ | 例: `01JF3Q8Z5N6V7W8X9Y0ZABCDEF` |
| `display_id` | string | ○ | 画面表示用の短い番号。形式は `INC-YYYYMMDD-XXXX` (下記) |
| `schema_version` | integer | ○ | データ形式のバージョン。現在は `1` |
| `version` | integer | ○ | 更新ごとに 1 増やす。条件付き更新 (楽観ロック) に使う |
| `title` | string | ○ | 例: `ALB 5xx 増加 (shop-prod-alb)` |
| `status` | IncidentStatus | ○ | Incident の対応状況 (下記) |
| `severity` | Severity | ○ | `critical` / `high` / `medium` / `low` |
| `scenario` | Scenario | ○ | `alb_5xx_increase` / `other` (分析の対象外) |
| `account_id` | string | ○ | 対象の AWS アカウント ID |
| `region` | string | ○ | 対象のリージョン |
| `dedup_key` | string | ○ | 重複排除のキー。現在はアラームの ARN |
| `trigger` | AlarmTrigger | ○ | 起点のアラーム |
| `impact` | Impact | ○ | 影響範囲 |
| `investigation_window` | InvestigationWindow | ○ | 調査対象の時間窓 |
| `timeline` | TimelineEvent[] | ○ | 時系列の出来事。古い順 |
| `evidence` | Evidence[] | ○ | 収集した証拠。空でもよい |
| `analysis` | Analysis | ○ | AI 分析の状態と結果 |
| `feedback` | Feedback | ○ | 人による判定。Step 1 は表示のみ |
| `detected_at` | datetime | ○ | アラームの発火時刻 |
| `created_at` | datetime | ○ | レコードの作成時刻 |
| `updated_at` | datetime | ○ | レコードの更新時刻 |
| `resolved_at` | datetime \| null | | 解決した時刻 |

`display_id` は次の 2 つから作る。

- `YYYYMMDD`: `detected_at` を JST に変換した日付
- `XXXX`: `id` (ULID) の末尾 4 文字

### IncidentStatus

Incident の対応状況を表す。分析の進み具合は `analysis.status` で表す。

| 値 | 意味 | 誰が変えるか |
|---|---|---|
| `open` | 対応中 | 作成時の初期値 |
| `mitigated` | 影響は収まったが、原因の確認が残っている | 人 |
| `resolved` | 解決済み | 人 |

- アラームの復旧 (OK) は `trigger.recovered_at` に記録するだけとし、状態は自動で変えない。
- 状態を変える操作は Step 2 で追加する ([04. API](04-api.md#patch-apiv1incidentsincident_id))。3 つの状態の間は、どの向きにも変えられる。
- `resolved` にすると `resolved_at` に時刻を入れる。`resolved` から別の状態に変えると null に戻す。

### 重複排除

- 同じ `dedup_key` で `status` が `open` の Incident があれば、新しく作らず `timeline` に追記する。
- ただし、復旧から 60 分を超えた再発は、新しい Incident にする。
- 詳しい条件は [06. インフラ・IAM](06-infrastructure.md#重複と再発) に従う。

## AlarmTrigger

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `alarm_name` | string | ○ | |
| `alarm_arn` | string | ○ | |
| `alarm_type` | AlarmType | ○ | アラームの種類 (下記) |
| `namespace` | string \| null | | 例: `AWS/ApplicationELB` |
| `metric_name` | string \| null | | 例: `HTTPCode_Target_5XX_Count` |
| `expression` | string \| null | | 計算式、複合アラームの条件式、ログの検索式のいずれか |
| `threshold` | number \| null | | しきい値 |
| `comparison` | string \| null | | 例: `GreaterThanThreshold`。アラームの設定を読めなければ `unknown` |
| `state_changed_at` | datetime | ○ | 最初に ALARM になった時刻 |
| `reason` | string | ○ | 最初に ALARM になった理由 (stateReason) |
| `recovered_at` | datetime \| null | | OK に戻った時刻。未復旧なら null。再発したら null に戻す |
| `fired_count` | integer | ○ | この Incident で ALARM になった回数。1 以上 |
| `last_fired_at` | datetime | ○ | 最後に ALARM になった時刻。`state_changed_at` 以降 |

### AlarmType

アラームの種類によって、値を持つフィールドが決まる。

| 値 | 意味 | `namespace` / `metric_name` | `expression` | `threshold` | `comparison` |
|---|---|---|---|---|---|
| `metric` | 1 つのメトリクスを監視する | 必須 | null | 必須 | 必須 |
| `metric_math` | 計算式の結果を監視する。例は 5xx 率 | null | 必須 | 必須 | 必須 |
| `anomaly_detection` | 普段の範囲から外れたことを検知する | null | 必須 | null | 必須 |
| `composite` | 複数のアラームを組み合わせる | null | 必須 | null | null |
| `log` | ログの検索結果を監視する | null | 必須 | 必須 | 必須 |

この組み合わせに反するデータは検証エラーにする。

## Impact

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `summary` | string | ○ | 影響の要約 |
| `affected_resources` | AwsResource[] | ○ | 影響を受けたリソース |
| `started_at` | datetime | ○ | 影響の開始時刻 |
| `ended_at` | datetime \| null | | 影響の終了時刻 |
| `peak_error_rate_percent` | number \| null | | エラー率の最大値 |
| `estimated_failed_requests` | integer \| null | | 失敗したリクエスト数の推定 |

### AwsResource

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `resource_type` | string | ○ | CloudFormation の型名。例: `AWS::ElasticLoadBalancingV2::LoadBalancer` |
| `resource_id` | string | ○ | ARN または ID |
| `name` | string | ○ | 表示名 |
| `account_id` | string | ○ | 将来の複数アカウント対応に備えて持つ |
| `region` | string | ○ | |

## InvestigationWindow

調査で参照した時間の範囲。分析を後から再現・検証するために残す。

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `start` | datetime | ○ | 既定はアラーム発火の 60 分前 |
| `end` | datetime \| null | | 証拠の収集を終えた時刻。収集が終わるまでは null |

## TimelineEvent

Incident の出来事を時系列で記録する。人の操作の記録 (監査ログ) も兼ねる。

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `at` | datetime | ○ | 出来事の時刻 |
| `kind` | TimelineKind | ○ | 下記 |
| `summary` | string | ○ | 出来事の説明 |
| `actor` | string | ○ | `system` / `ai` / `user` |
| `actor_id` | string \| null | | 操作した人の識別子。`actor` が `user` のときだけ持つ |
| `evidence_ids` | string[] | ○ | 関連する証拠。空でもよい |

- `actor_id` には、認証の仕組みが発行する ID を入れる。メールアドレスや氏名は入れない。
- 認証のないローカルでは、`actor_id` は null とする。

TimelineKind の値:

| 値 | 意味 |
|---|---|
| `change_detected` | デプロイや設定変更を検出した (CloudTrail など) |
| `alarm_triggered` | アラームが ALARM になった |
| `alarm_recovered` | アラームが OK に戻った |
| `analysis_started` | 分析を始めた |
| `analysis_succeeded` | 分析が終わった |
| `analysis_failed` | 分析が失敗した |
| `status_changed` | Incident の状態が変わった |
| `feedback_added` | 人が原因候補を判定した |

## Evidence (証拠)

証拠は種類ごとに形が違う。`type` で種類を判別する。

共通のフィールド:

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `id` | string | ○ | Incident の中で一意。形式は `EV-1`, `EV-2`, ... |
| `type` | EvidenceType | ○ | `metric` / `log` / `cloudtrail_event` / `resource_state` |
| `title` | string | ○ | 何が観測されたか |
| `summary` | string | ○ | なぜ重要か |
| `source` | string | ○ | 取得元。例: `CloudWatch Metrics` |
| `observed_at` | datetime | ○ | 観測した時刻 |
| `console_url` | string \| null | | AWS コンソールへのリンク。根拠を辿るために使う |

種類ごとのフィールド:

| type | 追加のフィールド |
|---|---|
| `metric` | `namespace`, `metric_name`, `dimensions`, `stat`, `unit`, `datapoints[{timestamp, value}]` |
| `log` | `log_group`, `query`, `lines[{timestamp, message}]` |
| `cloudtrail_event` | `event_name`, `event_source`, `event_id`, `user_identity`, `resources[]`, `request_parameters` |
| `resource_state` | `resource` (AwsResource), `state` (キーと値) |

追加のフィールドの型は次のとおり。表にないものは string とする。null を許すフィールド以外は必須とする。

| フィールド | 型 | 説明 |
|---|---|---|
| `dimensions` | map (string → string) | 例: `{"LoadBalancer": "app/shop-prod-alb/0123456789abcdef"}` |
| `unit` | string \| null | 単位がなければ null |
| `datapoints` | `{timestamp: datetime, value: number}[]` | 空でもよい |
| `query` | string \| null | クエリを使わずに取得したら null |
| `lines` | `{timestamp: datetime, message: string}[]` | 空でもよい |
| `user_identity` | string | 実行者の ARN または名前 |
| `resources` | string[] | 対象リソースの ARN または名前。空でもよい |
| `request_parameters` | JSON オブジェクト \| null | CloudTrail の記録のまま持つ。記録になければ null |
| `resource` | AwsResource | 状態を調べたリソース |
| `state` | map (string → string) | 値は表示用の文字列にそろえる |

- ログ行とデータポイントは、画面に必要な抜粋だけを持つ。
- 大きな生データは S3 に置く ([06. インフラ・IAM](06-infrastructure.md#大きなデータ))。

## Analysis (AI 分析)

最新の分析の状態と結果を持つ。

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `status` | AnalysisStatus | ○ | 下記 |
| `analyzer` | string | ○ | `mock` / `bedrock` |
| `model_id` | string \| null | | 使用したモデル ID |
| `started_at` | datetime \| null | | 分析の開始時刻 |
| `finished_at` | datetime \| null | | 分析の終了時刻 |
| `conclusion` | Conclusion \| null | | 成功時のみ。下記 |
| `summary` | string \| null | | 成功時のみ。2〜3 文の要約 |
| `cause_candidates` | CauseCandidate[] | ○ | 順序は下記の「原因候補の並び順」に従う。空でもよい |
| `recommended_actions` | RecommendedAction[] | ○ | priority の順。空でもよい |
| `open_questions` | string[] | ○ | 確認できなかった点 |
| `error` | string \| null | | 失敗時のみ。失敗の理由 |

AnalysisStatus の値:

| 値 | 意味 |
|---|---|
| `pending` | まだ始まっていない |
| `running` | 証拠の収集または分析の途中 |
| `succeeded` | 分析が終わった |
| `failed` | 分析が失敗した。`error` に理由を入れる |
| `not_supported` | 分析の対象外。`scenario` が `other` のとき |

Conclusion の値:

| 値 | 意味 |
|---|---|
| `identified` | 根拠のある原因候補がある。`ruled_out` 以外の候補が 1 件以上必要 |
| `inconclusive` | 根拠が足りない。画面では「原因不明」と表示する |

再分析の履歴の持ち方は、Step 3 の `07-ai-analysis.md` で決める。

### CauseCandidate (原因候補)

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `id` | string | ○ | 形式は `C-1`, `C-2`, ... |
| `title` | string | ○ | |
| `description` | string | ○ | |
| `confidence` | number | ○ | AI が自己申告する確からしさ。0.0 以上 1.0 以下。並び順に使い、画面には表示しない |
| `likelihood` | Likelihood | ○ | `likely` / `possible` / `ruled_out` |
| `evidence_ids` | string[] | ○ | 根拠の証拠 ID。**1 件以上必須** |

#### 原因候補の並び順

1. `likelihood` を `likely`、`possible`、`ruled_out` の順に並べる。
2. 同じ `likelihood` の中では、`confidence` の高い順に並べる。

画面には `likelihood` だけを表示する。この順にしないと、「可能性あり」が「有力」より上に並ぶことがあるためである。

`ruled_out` は否定された候補を表す。否定の根拠を示すために残す。

### RecommendedAction (推奨対応)

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `id` | string | ○ | 形式は `A-1`, `A-2`, ... |
| `title` | string | ○ | |
| `description` | string | ○ | |
| `priority` | integer | ○ | 1 が最優先 |
| `risk` | ActionRisk | ○ | 下記 |
| `related_cause_ids` | string[] | ○ | 関連する原因候補 ID。空でもよい |

ActionRisk の値:

| 値 | 意味 |
|---|---|
| `read_only` | 確認するだけの対応 |
| `requires_approval` | リソースの変更を伴う。人の承認が必要 |

MVP では、推奨対応は提案だけを行う。システムが実行することはない。

## Feedback (人による判定)

AI の原因候補が当たっていたかを記録する。AI の精度を測るために使う。Step 1 ではモックデータの表示だけを行い、入力する API は後の Step で作る。

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `cause_verdicts` | CauseVerdict[] | ○ | 原因候補ごとの判定。空でもよい |
| `confirmed_root_cause` | string \| null | | 人が確定した根本原因 |

CauseVerdict:

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `cause_id` | string | ○ | 判定した原因候補 ID |
| `verdict` | string | ○ | `correct` / `incorrect` / `unsure` |
| `comment` | string \| null | | |
| `judged_at` | datetime | ○ | |

## 参照の整合性

次の参照は、すべて同じ Incident の中に実在しなければならない。満たさないデータは検証エラーにする。

| 参照元 | 参照先 |
|---|---|
| `analysis.cause_candidates[].evidence_ids` | `evidence[].id` |
| `analysis.recommended_actions[].related_cause_ids` | `analysis.cause_candidates[].id` |
| `timeline[].evidence_ids` | `evidence[].id` |
| `feedback.cause_verdicts[].cause_id` | `analysis.cause_candidates[].id` |

ID の重複も検証エラーにする。対象は証拠・原因候補・推奨対応の ID。

## 状態の組み合わせ

`analysis.status` によって、値を持つフィールドが決まる。

| analysis.status | conclusion / summary | cause_candidates | error |
|---|---|---|---|
| `pending` | null | 空 | null |
| `running` | null | 空 | null |
| `succeeded` | 必須 | `conclusion` による (下記) | null |
| `failed` | null | 空 | 必須 |
| `not_supported` | null | 空 | null |

`succeeded` のときの `cause_candidates` は、`conclusion` によって決まる。

- `identified`: `ruled_out` 以外の候補が 1 件以上必要
- `inconclusive`: 空でもよい

`investigation_window.end` は、`analysis.status` によって次のように決まる。

- `pending` / `not_supported`: null
- `running` / `failed`: 証拠の収集を終えていれば値を持つ。終えていなければ null
- `succeeded`: 必須

`not_supported` になるのは `scenario` が `other` のときだけとする。逆に、`other` なら必ず `not_supported` とする。

この組み合わせに反するデータは検証エラーにする。

## IncidentSummary (一覧用)

一覧の API は、次の軽い要約を返す。

| フィールド | 説明 |
|---|---|
| `id`, `display_id`, `title`, `status`, `severity`, `scenario` | Incident と同じ |
| `analysis_status` | `analysis.status` |
| `conclusion` | `analysis.conclusion`。分析が成功していなければ null |
| `top_cause` | `ruled_out` 以外で、並び順が先頭の原因候補のタイトル。なければ null |
| `top_cause_likelihood` | その原因候補の `likelihood`。なければ null |
| `recovered_at`, `fired_count`, `last_fired_at` | `trigger` と同じ |
| `confirmed_root_cause` | `feedback.confirmed_root_cause`。なければ null |
| `detected_at`, `updated_at` | Incident と同じ |

## モックデータ (Step 1)

Step 1 では、ALB 5xx 増加のモックデータを 4 件用意する。画面の表示パターンを網羅するためである。

| # | status | analysis.status | 内容 | 確かめたい表示 |
|---|---|---|---|---|
| 1 | `open` | `succeeded` (identified) | デプロイ直後の環境変数の設定漏れで、Target 5xx が増加 | 原因の特定、CloudTrail の根拠、承認が必要な対応 |
| 2 | `mitigated` | `failed` | タスクのメモリ不足でターゲットが unhealthy になり、ELB 502 が増加。分析は失敗 | 影響が収まった状態の表示、分析の失敗表示、証拠だけの表示 |
| 3 | `resolved` | `succeeded` (inconclusive) | 短時間の 5xx スパイク。外部 API のタイムアウトが見えるが断定できない | 「原因不明」、未確認事項、人の判定 |
| 4 | `open` | `pending` | アラームを受け取った直後 | 分析待ちの表示 |

- モックデータは `backend/app/data/` に JSON で置く。
- 読み込み時にモデルで検証する。

## 受け入れ条件

各条件の先頭に確認方法を示す。

- [ ] [テスト] モックデータ 4 件が、すべてモデルの検証を通る
- [ ] [テスト] モックデータに `open` / `mitigated` / `resolved` がすべて含まれる
- [ ] [テスト] 原因候補が存在しない証拠 ID を参照すると、検証エラーになる
- [ ] [テスト] 推奨対応・タイムライン・判定が存在しない ID を参照すると、検証エラーになる
- [ ] [テスト] 証拠・原因候補・推奨対応の ID が重複すると、検証エラーになる
- [ ] [テスト] 原因候補の `evidence_ids` が空だと、検証エラーになる
- [ ] [テスト] `confidence` が 0.0〜1.0 の範囲外だと、検証エラーになる
- [ ] [テスト] 「状態の組み合わせ」に反するデータは、検証エラーになる
- [ ] [テスト] 5 種類の `alarm_type` のデータが、それぞれ検証を通る
- [ ] [テスト] `alarm_type` の表の組み合わせに反するデータは、検証エラーになる
- [ ] [テスト] `fired_count` が 0 のデータと、`last_fired_at` が `state_changed_at` より前のデータは、検証エラーになる
- [ ] [テスト] `actor` が `user` 以外で `actor_id` を持つデータは、検証エラーになる
- [ ] [テスト] `scenario` の `other` と `analysis.status` の `not_supported` は、一方だけだと検証エラーになる
- [ ] [テスト] 未知のフィールドを含むデータは、検証エラーになる
- [ ] [テスト] タイムゾーンのない日時は、検証エラーになる
- [ ] [テスト] `identified` なのに `ruled_out` 以外の原因候補がないと、検証エラーになる
- [ ] [テスト] `IncidentSummary` の `top_cause` が、`ruled_out` 以外で並び順が先頭の原因候補になる
- [ ] [テスト] `possible` の `confidence` が `likely` より高くても、`top_cause` は `likely` の候補になる
- [ ] [テスト] 「原因候補の並び順」に反するデータは、検証エラーになる
- [ ] [テスト] `top_cause_likelihood` が、`top_cause` と同じ原因候補の `likelihood` になる
- [ ] [テスト] `ruled_out` 以外の原因候補がなければ、`top_cause` と `top_cause_likelihood` が null になる
- [ ] [テスト] `IncidentSummary` の `conclusion` が、`analysis.conclusion` と一致する
- [ ] [テスト] `IncidentSummary` の `recovered_at`、`fired_count`、`last_fired_at`、`confirmed_root_cause` が、元の Incident と一致する
- [ ] [テスト] `display_id` が `INC-YYYYMMDD-XXXX` の形式で、`detected_at` の JST の日付と `id` の末尾 4 文字に一致する
- [ ] [静的チェック] モックデータに、ダミー以外の AWS アカウント ID が含まれていない
