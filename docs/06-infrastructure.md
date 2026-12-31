# 06. インフラ

本書は、Step 2 で AWS に作るものと、その動きを定める。対象は、アラームの取込、メール通知、API と画面の公開である。

全体の構成は [02. アーキテクチャ](02-architecture.md)、データの形は [03. データモデル](03-data-model.md)、API は [04. API](04-api.md) を正とする。

設計上のポイントは次の 5 つ。

1. **通知と取込を分ける。** 本システムが止まっても、CloudWatch からメールが届く。
2. **アラームを取りこぼさない。** 処理に失敗したイベントはキューに残し、人に知らせる。
3. **同じイベントが何度届いても、結果は変わらない。** AWS は同じイベントを 2 回以上届けることがあるためである。
4. **監視対象の AWS リソースは変更しない。** 権限は参照だけにする。
5. **使わない間は、ほとんど費用がかからない。** 常時課金のサーバーは置かない。

## インフラ構成図

矢印は、要求やデータの流れる向きを示す。色は次の 3 つに分ける。

- 青: Step 2 で作るもの
- 黄: Step 3 で追加するもの。枠と線は破線にする
- 白: 監視対象 (既存) と利用者

```mermaid
---
config:
  theme: base
  themeVariables:
    primaryColor: "#ffffff"
    primaryTextColor: "#333333"
    primaryBorderColor: "#808080"
    lineColor: "#666666"
    textColor: "#333333"
    titleColor: "#333333"
    clusterBkg: "#ffffff"
    clusterBorder: "#bfbfbf"
    edgeLabelBackground: "#ffffff"
  flowchart:
    curve: stepAfter
---
flowchart TB
  USER(["利用者 (ブラウザ)"])

  subgraph AWS["AWS アカウント"]
    subgraph GLOBAL["グローバル"]
      CF["CloudFront<br/>画面の配信"]
      BUDGET["AWS Budgets<br/>月額費用の監視"]
    end

    subgraph REGION["東京リージョン (ap-northeast-1)"]
      subgraph WEB["画面と API"]
        WEBS3[("S3<br/>画面のファイル")]
        COG["Cognito<br/>ログイン"]
        GW["API Gateway<br/>トークンの検証"]
        API["Lambda<br/>api"]
      end

      subgraph TARGET["監視対象 (既存)"]
        APP["ALB など"]
        ALARM["CloudWatch Alarm"]
      end

      subgraph INGEST["取込"]
        EB["EventBridge<br/>ルール"]
        ING["Lambda<br/>ingest"]
        DLQ["SQS<br/>失敗したイベント"]
      end

      subgraph STEP3["Step 3 で追加"]
        Q["SQS<br/>調査の依頼"]
        INV["Lambda<br/>investigate"]
        BR["Bedrock<br/>AI 分析"]
        EVS3[("S3<br/>証拠の生データ")]
      end

      DDB[("DynamoDB<br/>Incident")]

      subgraph NOTIFY["監視と通知"]
        SYS["CloudWatch Alarm<br/>本システム用"]
        SNS["SNS<br/>通知用トピック"]
      end
    end
  end

  MAIL(["利用者 (メール)"])

  USER -->|画面を開く| CF
  USER -->|ログイン| COG
  USER -->|データの取得と更新| GW
  CF --> WEBS3
  GW --> API
  API --> DDB

  APP -->|メトリクス| ALARM
  ALARM -->|状態変化| EB
  ALARM -->|発火・復旧| SNS
  EB --> ING
  EB -->|失敗| DLQ
  ING -->|失敗| DLQ
  ING --> DDB

  DLQ -->|滞留| SYS
  GW -->|5xx| SYS
  SYS --> SNS
  SNS --> MAIL
  BUDGET --> MAIL

  ING -.-> Q
  Q -.-> INV
  APP -.->|参照のみ| INV
  INV -.-> BR
  INV -.-> EVS3
  INV -.-> DDB

  classDef step2 fill:#e8f1fb,stroke:#5b8dbf
  classDef step3 fill:#fdf3e1,stroke:#c99a4b,stroke-dasharray:5 5
  class CF,BUDGET,WEBS3,COG,GW,API,EB,ING,DLQ,DDB,SYS,SNS step2
  class Q,INV,EVS3,BR step3
  style STEP3 stroke-dasharray:5 5
```

- Lambda は、自分で作った VPC にはつながない。理由は「[ネットワーク](#ネットワーク)」に書く。
- IAM ロールと CloudWatch Logs は、図を読みやすくするために省いた。内容は「[IAM](#iam)」と「[本システムの監視](#本システムの監視)」に書く。
- 構成を変えるときは、テンプレートと同じ PR でこの図も更新する。

### 作るリソース

テンプレートは `infra/template.yaml` の 1 つにまとめ、1 つのスタックとしてデプロイする。

| 論理名 | 種類 | 役割 |
|---|---|---|
| `NotificationTopic` | SNS トピック | メール通知 |
| `IngestFunction` | Lambda | アラームのイベントから Incident を作る |
| `IngestDlq` | SQS キュー | 処理に失敗したイベントを残す |
| `IncidentsTable` | DynamoDB テーブル | Incident の保存 |
| `HttpApi` | API Gateway (HTTP API) | API の入口。認証を確かめる |
| `ApiFunction` | Lambda | FastAPI アプリ |
| `UserPool`、`UserPoolClient` など | Cognito | ログイン |
| `WebBucket` | S3 バケット | 画面の静的ファイル |
| `WebDistribution` | CloudFront | 画面の配信 |
| `MonthlyBudget` | AWS Budgets | 月額費用の通知 |
| `DlqAlarm`、`ApiErrorAlarm` | CloudWatch Alarm | 本システム自身の監視 |

- Lambda は Python 3.13 と arm64 で動かす。
- `IncidentsTable` と `UserPool` は、スタックを消しても残す (`DeletionPolicy: Retain`)。
- 証拠を集める Lambda と S3 バケットは、Step 3 で追加する。

## メール通知

アラームが発火したときと、復旧したときにメールを送る。復旧も送るのは、対応を続けるかを判断できるようにするためである。

| 項目 | 内容 |
|---|---|
| 送信元 | CloudWatch Alarm から SNS に直接送る |
| 送るタイミング | `ALARM` になったときと、`OK` になったとき |
| 送信先 | SAM パラメータ `NotificationEmail` |
| 本文 | SNS の標準の形式 |

- CloudWatch は、状態が変わったときだけ送る。`ALARM` のままでも、繰り返しは送らない。
- トピックに送れるのは、同じアカウントの CloudWatch Alarm だけにする。
- トピックは暗号化しない。AWS 管理の鍵で暗号化すると、CloudWatch から送れなくなるためである。自分で管理する鍵には月額料金がかかる。

### 人が行う設定

1. デプロイの後に届く確認メールで、リンクを選んで購読を承認する。
2. SNS コンソールで、購読の状態が「確認済み」であることを確かめる。
3. 監視対象のアラームで、`ALARM` と `OK` の両方のアクションにトピックを指定する。
4. テスト用のアラームを発火させ、メールが届くことを確かめる。

アラームの説明欄に画面の URL を書くと、メールから画面を開ける。

## アラームの取込

### 受け取るイベント

EventBridge ルールは、`CloudWatch Alarm State Change` のイベントを受け取る。対象は、新しい状態が `ALARM` か `OK` のものとする。`INSUFFICIENT_DATA` (データ不足) は受け取らない。

次の名前で始まるアラームは、`IngestFunction` が何もせずに終える。

| 名前の先頭 | 理由 |
|---|---|
| `TargetTracking-` | Auto Scaling が自動で作る。正常なときも `ALARM` になる |
| `aisre-system-` | 本システム自身のアラーム。メールだけで知らせる |

それ以外は、すべて Incident として記録する。

- ミュート中のアラームも記録する。ミュート中の発火は、後からイベントとして届き直さないためである。
- ミュート中であれば、`timeline` の説明に「通知はミュート中」と書く。

### 分析の対象

アラームが見ているメトリクスで、`scenario` を決める。

| 条件 | `scenario` | `analysis.status` の初期値 |
|---|---|---|
| `AWS/ApplicationELB` の 5xx のメトリクスを含む | `alb_5xx_increase` | `pending` |
| それ以外 | `other` | `not_supported` |

- 5xx のメトリクスは、`HTTPCode_Target_5XX_Count` と、`HTTPCode_ELB_5` で始まるものとする。
- 計算式のアラームでは、式の材料になるメトリクスも調べる。
- 複合アラームは `other` とする。イベントに、元のメトリクスが含まれないためである。

### アラームの種類の判定

`alarm_type` は、イベントの `detail.configuration` から上の行を優先して決める。

| 条件 | `alarm_type` | `expression` に入れる値 |
|---|---|---|
| `alarmRule` がある | `composite` | `alarmRule` |
| `queryString` がある | `log` | `queryString` と `aggregationExpression` を改行でつないだもの |
| `ANOMALY_DETECTION_BAND` を含む式がある | `anomaly_detection` | その式 |
| `returnData` が true の式がある | `metric_math` | その式 |
| `returnData` が true のメトリクスがある | `metric` | null |

どれにも当てはまらなければエラーにする。イベントは `IngestDlq` に残るため、人が確かめられる。

### Incident の初期値

| フィールド | 値 |
|---|---|
| `title` | `alb_5xx_increase` は `ALB 5xx 増加 (<ALB 名>)`。`other` はアラーム名 |
| `status` | `open` |
| `severity` | アラームのタグで決める (下記) |
| `dedup_key` | アラームの ARN |
| `detected_at`、`trigger.state_changed_at`、`impact.started_at` | イベントの `detail.state.timestamp` |
| `trigger.reason` | イベントの `detail.state.reason` |
| `trigger.threshold`、`trigger.comparison` | 下の「しきい値と比較方法」に従う |
| `impact.summary` | `アラーム <アラーム名> が発火しました。影響の範囲は未調査です。` |
| `impact.affected_resources` | ALB のディメンションがあれば、その ALB。なければ空 |
| `investigation_window` | `start` は発火の 60 分前、`end` は null |
| `analysis.analyzer` | `bedrock` |
| `timeline` | `alarm_triggered` を 1 件 |

ALB 名が分からなければ、代わりにアラーム名を使う。

### 重大度

アラームのタグ `aisre:severity` で決める。値は `critical` / `high` / `medium` / `low` のいずれかとする。

- タグは `cloudwatch:ListTagsForResource` で読む。
- タグがない場合、値が定義外の場合、読み取りに失敗した場合は `medium` とする。

### しきい値と比較方法

比較方法 (`GreaterThanThreshold` など) は、イベントに含まれないことが多い。そのため `cloudwatch:DescribeAlarms` でアラームの設定を読む。

- 設定を読めなければ、しきい値はイベントの `reasonData` から取る。比較方法は `unknown` とする。
- しきい値も取れなければエラーにし、再試行に任せる。
- 種類が `log` なら、どちらもイベントの `detail.configuration` にあるため、その値を使う。
- 値を持たない種類では null にする ([AlarmType](03-data-model.md#alarmtype))。

## 重複と再発

### 新しい Incident にする条件

`ALARM` を受け取ったら、同じ `dedup_key` の最新の Incident を調べる。

| 最新の Incident | 動き |
|---|---|
| ない | 新しく作る |
| `mitigated` か `resolved` | 新しく作る |
| `open` で、まだ復旧していない | 追記する |
| `open` で、復旧から 60 分以内 | 追記する |
| `open` で、復旧から 60 分を超えた | 新しく作る |

60 分は、調査対象の時間 (発火の 60 分前から) に合わせた値である。これを超えると前回の証拠が範囲から外れるため、別の障害として調べ直す。

### 追記するときの動き

`ALARM` で追記するとき:

- `timeline` に `alarm_triggered` を足す。
- `trigger.fired_count` を 1 増やし、`trigger.last_fired_at` を更新する。
- `trigger.recovered_at` を null に戻す。

`OK` を受け取ったとき:

- 最新の Incident の `trigger.recovered_at` に時刻を記録する。
- `timeline` に `alarm_recovered` を足す。
- Incident の `status` は変えない。
- `status` が `mitigated` や `resolved` でも記録する。
- すでに復旧を記録済みか、対象の Incident がなければ、Incident は変えない。

`timeline` が 200 件に達したら、アラームの出来事は足さない。発火と復旧を繰り返すアラームで、保存の上限を超えないようにするためである。`fired_count` と時刻の更新は続ける。

### 重複と順序の入れ替わり

イベントは、重複して届くことも、順序が入れ替わって届くこともある。順序は、届いた順ではなく `detail.state.timestamp` で判断する。

- `last_fired_at` 以前の `ALARM` は、処理済みとして何もしない。
- 記録済みの最後の `OK` 以前の `OK` も、何もしない。
- `last_fired_at` より前の `OK` では、`recovered_at` を変えない。
- `ALARM` より新しい `OK` が先に届いていたら、`recovered_at` にその時刻を入れる。このとき新しい Incident を作るなら、`timeline` に `alarm_recovered` も足す。
- `state_changed_at` より前の `OK` は、前の障害のものなので、Incident を変えない。
- `timeline` は、出来事の時刻の順に並べる。

判断に使う情報は、アラームごとの控えとして DynamoDB に 1 件ずつ持つ。控えには、最新の Incident の ID と、最後の `OK` の時刻を入れる。

どちらも、読むときは強い整合性で最新の値を読む。書くときは、Incident と控えを 1 つのトランザクションで書く。同時に別の処理が書いていたら、読み直して最大 3 回までやり直す。

## 失敗したときの扱い

| 場面 | 動き |
|---|---|
| EventBridge が Lambda を呼べない | EventBridge が再試行し、だめなら `IngestDlq` に残す |
| `IngestFunction` がエラーになる | Lambda が 2 回まで再試行し、だめなら `IngestDlq` に残す |
| `ApiFunction` がエラーになる | 画面に `500` を返す。画面から再試行できる |

| 設定 | 値 |
|---|---|
| `IngestFunction` のタイムアウト | 30 秒 |
| `ApiFunction` のタイムアウト | 10 秒 (画面が待つ時間と同じ) |
| `IngestDlq` の保持期間 | 14 日 |

`IngestDlq` に届いたら、人が次の手順で対応する。

1. メッセージの内容とログから、原因を確かめて直す。
2. メッセージに含まれる元のイベントを使って、`IngestFunction` を実行し直す。
3. Incident が作られたことを確かめ、メッセージを消す。

古いイベントを実行し直しても、上の「重複と順序の入れ替わり」の規則により、新しい記録は壊れない。

## データの保存

### DynamoDB

テーブルは 1 つにする。料金は使った分だけのオンデマンドとする。

| 項目 | `pk` の値 | 主な属性 |
|---|---|---|
| Incident | `INCIDENT#<id>` | `body`、`summary`、`version`、`expires_at`、一覧用のキー |
| アラームの控え | `ALARM#<アラームの ARN>` | `incident_id`、`last_ok_at`、`version`、`expires_at` |

- `body` には、Incident 全体を JSON 文字列で入れる。読み書きのたびに `models.py` のモデルで検証する。
- `summary` には、`IncidentSummary` を入れる。
- 更新は、読んだときの `version` と一致する場合だけ成功させる。

一覧のために、索引 (GSI) を 2 つ置く。

| 索引 | パーティションキー | ソートキー |
|---|---|---|
| `by_detected_at` | `list_pk` (固定値 `INCIDENT`) | `list_sk` |
| `by_status` | `status` | `list_sk` |

- `list_sk` は `<detected_at>#<id>` とする。桁数をそろえた UTC の文字列にし、時刻順に並べる。
- 索引には `summary` だけを載せる。一覧で証拠まで読まないためである。
- 索引への反映は少し遅れる。状態を変えた直後の一覧には、古い状態が出ることがある。

### 大きなデータ

DynamoDB の 1 件の上限は 400KB である。そのため、証拠の生データは Step 3 で作る S3 バケットに置く。

- Incident の `body` には、画面に出す抜粋だけを入れる。
- `body` が 350KB を超える書き込みは、エラーにする。
- 抜粋の件数と文字数の上限は、`07-ai-analysis.md` で決める。

### 保持期間と保護

| データ | 保持期間 | 保護 |
|---|---|---|
| Incident とアラームの控え | 最後の更新から 365 日 (TTL で削除) | 暗号化、復元機能 (PITR)、削除保護 |
| 証拠の生データ (Step 3) | 90 日 | 暗号化、公開の禁止 |
| Lambda と API Gateway のログ | 30 日 | 暗号化 |
| 画面の静的ファイル | 期限なし | 公開の禁止。CloudFront からだけ読める |

TTL による削除は、期限から数日遅れることがある。

## 認証

Cognito でログインし、API Gateway がトークンを確かめる。ログインしていない人の要求は、Lambda に届く前に拒否する。

| 項目 | 内容 |
|---|---|
| 利用者の登録 | 管理者が作る。自分での登録は禁止する |
| 多要素認証 | 認証アプリ (TOTP) を必須にする |
| ログイン画面 | Cognito の標準の画面 (マネージドログイン) |
| 方式 | 認可コードフローと PKCE。画面は秘密値を持たない |
| 必要なスコープ | `aisre-api/access` |
| 有効期限 | アクセストークンは 60 分、更新用のトークンは 1 日 |
| ログインの戻り先 | `<WebDistribution の URL>/auth/callback` |
| ログアウトの戻り先 | `<WebDistribution の URL>/` |
| 料金プラン | Essentials |

- PKCE は、ログインの途中で認可コードを盗まれても使えなくする仕組みである。
- スコープを必須にするのは、API 用ではないトークンを拒否するためである。
- 画面の静的ファイルは、ログインなしで読める。Incident のデータは含まない。

ログインとログアウトの画面の動きは、[05-3. ログイン](05-ui/login.md) で定める。

IAM 認証と接続元 IP の制限は採らない。

- IAM 認証: ブラウザに AWS の認証情報を渡す仕組みが、別に必要になる。
- IP の制限: HTTP API は対応していない。外出先からも使えなくなる。

ローカルで動かすときは、これまでどおり認証なしとする。

## API の公開

| 項目 | 内容 |
|---|---|
| ルート | `GET /api/v1/{proxy+}` と `PATCH /api/v1/{proxy+}` |
| 認証 | すべてのルートで必須 |
| 流量制限 | 1 秒に 10 件、瞬間的に 20 件まで |
| ログ | アクセスログを CloudWatch Logs に出す。トークンは出さない |

- `/health`、`/docs`、`/openapi.json` は公開しない。
- `$default` ルートは作らない。ブラウザの事前確認 (`OPTIONS`) まで認証で拒否されるためである。

CORS は API Gateway に設定する。設定すると、API Gateway は FastAPI が付けた CORS ヘッダーを無視する。

| 項目 | 値 |
|---|---|
| 許可するオリジン | `WebDistribution` の URL |
| 許可するメソッド | `GET`、`PATCH` |
| 許可するヘッダー | `Authorization`、`Content-Type` |

`AISRE_CORS_ORIGINS` は、ローカルで動かすときに使う。

## 画面の配信

- `WebBucket` は非公開にし、CloudFront からだけ読めるようにする (OAC)。
- URL は CloudFront の標準のドメインを使う。独自ドメインは使わない。
- HTTP の要求は HTTPS に転送する。
- セキュリティ用のヘッダーは、CloudFront のマネージドポリシー (`SecurityHeadersPolicy`) で付ける。
- 静的エクスポートは `/incidents` の画面を `incidents.html` に出力する。拡張子のない URL には、CloudFront Functions で `.html` を補う。
- ファイルがなければ `404.html` を返す。

## IAM

Lambda ごとに別のロールを使い、必要な操作だけを許可する。

| ロール | 許可する操作 | 対象 |
|---|---|---|
| `IngestFunction` | `dynamodb:GetItem`、`dynamodb:PutItem` | `IncidentsTable` |
| | `cloudwatch:ListTagsForResource` | 同じアカウントとリージョンのアラーム |
| | `cloudwatch:DescribeAlarms` | `*` |
| | `sqs:SendMessage` | `IngestDlq` |
| `ApiFunction` | `dynamodb:GetItem`、`dynamodb:PutItem` | `IncidentsTable` |
| | `dynamodb:Query` | `IncidentsTable` の 2 つの索引 |

- 両方のロールに、自分のロググループへの書き込みを許可する。
- `cloudwatch:DescribeAlarms` の対象が `*` なのは、絞ると複合アラームの設定を読めないためである。
- 削除の権限は付けない。データの削除は TTL が行う。

## ネットワーク

Lambda は、自分で作った VPC のプライベートサブネットには置かない (D-39)。

- 使うサービスに、VPC の中からしか届かないものがない。
- VPC の外でも、インターネットから Lambda に直接はつながらない。Lambda を呼べるのは、IAM で許可した相手だけである。
- AWS のサービスとの通信は、HTTPS で暗号化し、IAM で認証する。
- VPC に置くと、CloudWatch を呼ぶためのエンドポイントが要る。2 つの AZ に置くと月 15 ドル前後かかり、費用の上限目安を超える。

残るリスクは、Lambda から外部への通信を止められないことである。不正なライブラリが混ざると、データを外に送られるおそれがある。次の 2 つで、起きる可能性と影響を小さくする。

- Lambda の権限を、[IAM](#iam) の表の操作だけに絞る。
- 依存ライブラリの版を、ロックファイルで固定する。

次のどれかに当てはまったら、見直す。

- RDS など、VPC の中にあるリソースを使う。
- 社内の規程で、VPC の利用や外部への通信の制限が求められる。
- Step 3 で、機密情報を含むログを扱う。Step 3 の設計で必ず確認する。

## 調査の起動と費用の歯止め (Step 3 の前提)

Step 3 で証拠の収集と分析を足すときの枠組みを、先に決めておく。Budgets は通知するだけで、処理を止めないためである。

| 項目 | 方針 |
|---|---|
| 起動の方法 | `IngestFunction` から SQS キューを経由して、`InvestigateFunction` を起動する |
| 同時実行数 | SQS の設定で最大 2 とする |
| 1 日の分析回数 | 最大 10 回。超えたら分析せず、理由を記録する |
| ログの検索範囲 | `investigation_window` の時間内に限る |
| 二重の分析の防止 | `analysis.status` を `pending` から `running` に変えられた処理だけが、Bedrock を呼ぶ |
| 失敗したとき | 専用の失敗キューに残し、取込と同じ方法で知らせる |

タイムアウトの値、検索するロググループの数の上限、`running` のまま止まったときの扱いは、`07-ai-analysis.md` で決める。

## 本システムの監視

次のアラームが発火したら、`NotificationTopic` からメールで知らせる。

| アラーム名 | 条件 | 意味 |
|---|---|---|
| `aisre-system-ingest-dlq` | `IngestDlq` のメッセージが 1 件以上 | 取り込めなかったアラームがある |
| `aisre-system-api-5xx` | API の 5xx が 5 分間に 3 件以上 | 画面が使えない |

`IngestFunction` のエラー数には、アラームを置かない。再試行で成功すれば対応は不要であり、だめなら `IngestDlq` に残るためである。

ログは JSON 形式で出す。

- 取込のログには、イベント ID、アラーム名、Incident ID、処理の結果を入れる。
- トークンとメールアドレスは、ログに出さない。

## 前提となるアラーム

監視対象のアラームは、人が作る。ALB 5xx の調査では、次の 3 つを推奨する。

| 目的 | メトリクスと統計 | しきい値 | 推奨の重大度 |
|---|---|---|---|
| アプリのエラー率 | 計算式 (下記)。1 分ごとの `Sum` | 5% 以上が、5 分間に 3 回 | `critical` |
| ALB 自身のエラー | `HTTPCode_ELB_5XX_Count` の 1 分ごとの `Sum` | 10 件以上が、5 分間に 3 回 | `high` |
| 異常なターゲット | `UnHealthyHostCount` の 1 分ごとの `Minimum` | 1 以上が 3 分続く | `high` |

エラー率の計算式は次のとおり。`errors` は `HTTPCode_Target_5XX_Count`、`requests` は `RequestCount` とする。

```text
IF(requests >= 20, 100 * FILL(errors, 0) / requests, 0)
```

- 1 分間のリクエストが 20 件未満なら、0% とみなす。少ないリクエストでの誤報を防ぐためである。
- データがない期間は、正常とみなす (`notBreaching`)。
- しきい値は出発点である。普段のエラー数を見て、人が調整する。
- 「異常なターゲット」は 5xx のメトリクスを含まないため、`scenario` は `other` になる。

## パラメータと環境変数

環境ごとに変わる値は、SAM パラメータで渡す。

| SAM パラメータ | 既定値 | 説明 |
|---|---|---|
| `NotificationEmail` | なし (必須) | 通知先のメールアドレス |
| `CognitoDomainPrefix` | なし (必須) | ログイン画面のドメインの先頭。リージョン内で重複できない |
| `MonthlyBudgetUsd` | `12` | 月額予算 (米ドル)。監視対象の費用も含む |

`ApiFunction` と `IngestFunction` には、次の環境変数をテンプレートで設定する。

| 環境変数 | 値 |
|---|---|
| `AISRE_DATA_SOURCE` | `dynamodb` |
| `AISRE_INCIDENTS_TABLE_NAME` | `IncidentsTable` の名前 |

画面のビルドでは、次の環境変数を使う。どれも公開されてよい値である。

| 環境変数 | 値 |
|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | `HttpApi` の URL |
| `NEXT_PUBLIC_COGNITO_ISSUER` | トークンの発行元の URL |
| `NEXT_PUBLIC_COGNITO_DOMAIN` | ログイン画面の URL |
| `NEXT_PUBLIC_COGNITO_CLIENT_ID` | `UserPoolClient` の ID |

Cognito の 3 つがすべて空なら、画面はログインを求めない。ローカルではこの状態で使う。一部だけが空なら、ビルドをエラーにする。設定の漏れに気付けるようにするためである。

## デプロイ

デプロイは人が行う。`AWS_PROFILE` と `AWS_REGION` を設定してから、次の順に進める。

1. `sam build` と `sam deploy --guided` で、スタックを作る。
2. 届いた確認メールで、通知の購読を承認する。
3. Cognito に自分の利用者を作る。
4. スタックの出力値を環境変数に入れて、画面をビルドする。
5. `aws s3 sync` で `out/` を `WebBucket` に送り、CloudFront のキャッシュを消す。
6. ログインし、認証アプリを登録する。
7. 監視対象のアラームに、通知先とタグを設定する。

- `sam deploy --guided` が作る `samconfig.toml` は、コミットしない。メールアドレスが入るためである。実装のときに `.gitignore` へ追加する。
- Lambda 用の `requirements.txt` は `uv.lock` から作り、コミットしない。

## ローカルでの動作確認

AWS にデプロイしなくても、PC の中で動きを確かめられるようにする。[AWS Emulator](https://docs.aws.amazon.com/emulator/latest/userguide/what-is-service.html) を Docker で動かし、AWS の代わりに使う。

| 使い方 | コマンド | データの置き場所 | 用途 |
|---|---|---|---|
| モック | `make dev` | `mock_incidents.json` | 画面を作る |
| エミュレーター | `make dev-emulator` | エミュレーターの DynamoDB | DynamoDB への保存と読み取りを確かめる |

- アプリのコードは変えない。接続先は、boto3 が読む標準の環境変数 `AWS_ENDPOINT_URL` で切り替える。
- 認証情報は、エミュレーターが作るものだけを使う。手元の AWS の認証情報とプロファイルは、起動するときに外す。
- `make dev-emulator` は、テーブルを作って疑似 Incident を入れる。テーブルがすでにあれば、何もしない。
- テーブルを作る処理は、接続先が自分の PC でなければエラーで止まる。実際の AWS に作らないためである。
- データはメモリーにだけある。`make emulator-down` で止めると消える。
- 利用状況の送信は止める。
- 取込の Lambda と EventBridge は、SAM テンプレートを作った後に、同じエミュレーターで確かめる。

エミュレーターは、IAM の権限を確かめない。権限、メールの送信、実際の性能は、デプロイした後に確かめる。

## 費用

Incident が月 30 件、利用者が 1 人なら、Step 2 の追加費用はほぼ 0 円と見込む。

| サービス | 見込み |
|---|---|
| Cognito | 無料枠内 (月 10,000 人まで) |
| CloudFront | 無料枠内 (月 1TB、1,000 万リクエストまで) |
| CloudWatch Alarm | 無料枠内 (10 個まで)。本システムが 2 個使う |
| AWS Budgets | 無料 (通知だけの場合) |
| DynamoDB、Lambda、API Gateway、S3、SQS、SNS | 使用量に応じた課金。月に数円程度 |

- 既存のアラームが多いと、CloudWatch Alarm の無料枠を超える。
- 東京リージョンの単価では計算していない。デプロイの前に AWS Pricing Calculator で確かめる。

`MonthlyBudget` は、実績が予算の 50% と 100% に達したとき、`NotificationEmail` に知らせる。

- 既定の 12 ドルは、1 ドル 160 円なら 1,920 円にあたる。上限目安の 2,000 円に収まる値とした。
- 対象はアカウント全体の費用である。監視対象の費用があれば、その分を足して指定する。

## 受け入れ条件

各条件の先頭に確認方法を示す。

取込:

- [ ] [テスト] `ALARM` のイベントから、「Incident の初期値」のとおりに Incident が作られる
- [ ] [テスト] 5 種類の `alarm_type` のイベントが、それぞれ正しく判定される
- [ ] [テスト] 判定できない形のイベントは、エラーになる
- [ ] [テスト] `TargetTracking-` と `aisre-system-` で始まるアラームでは、Incident が作られない
- [ ] [テスト] ALB 5xx 以外のアラームは、`other` と `not_supported` で記録される
- [ ] [テスト] 計算式の材料に ALB の 5xx があれば、`alb_5xx_increase` になる
- [ ] [テスト] ミュート中のアラームも記録され、`timeline` の説明で分かる
- [ ] [テスト] 重大度がタグで決まり、タグがない場合、定義外の場合、読み取りに失敗した場合は `medium` になる
- [ ] [テスト] アラームの設定を読めないとき、しきい値はイベントから取られ、比較方法は `unknown` になる

重複と再発:

- [ ] [テスト] 「新しい Incident にする条件」の 5 通りが、表のとおりになる
- [ ] [テスト] 復旧からちょうど 60 分の再発は追記され、60 分を超えると新しい Incident になる
- [ ] [テスト] 同じイベントを 2 回処理しても、結果が 1 回のときと同じになる
- [ ] [テスト] `OK` が `ALARM` より先に届いても、`recovered_at` が記録される
- [ ] [テスト] 遅れて届いた古い `OK` で、`recovered_at` が変わらない
- [ ] [テスト] 復旧しても `status` が変わらない
- [ ] [テスト] 同時に 2 つの `ALARM` を処理しても、Incident は 1 件になる
- [ ] [テスト] `timeline` が 200 件に達すると、アラームの出来事は増えず、`fired_count` は増える

保存:

- [ ] [テスト] DynamoDB の実装が、`04-api.md` の一覧と詳細の条件をモックと同じように満たす
- [ ] [テスト] `version` が一致しない更新は失敗し、保存済みのデータが変わらない
- [ ] [テスト] 書き込みのたびに、`expires_at` が 365 日後になる
- [ ] [テスト] `body` が 350KB を超える書き込みは、エラーになる

ローカルでの動作確認:

- [ ] [テスト] 作られるテーブルに、疑似 Incident がすべて入る
- [ ] [テスト] テーブルがすでにあれば、データが変わらない
- [ ] [テスト] 接続先が自分の PC でなければ、テーブルを作らずにエラーになる
- [ ] [目視] `make dev-emulator` で起動すると、画面に DynamoDB のデータが表示される

テンプレート:

- [ ] [ビルド] Cognito の環境変数の一部だけが空だと、画面のビルドがエラーになる
- [ ] [ビルド] `sam validate --lint` と `sam build` が通る
- [ ] [静的チェック] API のすべてのルートに認証とスコープが設定され、`$default` ルートがない
- [ ] [静的チェック] 許可する操作が「IAM」の表と一致し、`Resource: "*"` は `cloudwatch:DescribeAlarms` だけである
- [ ] [静的チェック] S3 バケットが非公開で、すべてのロググループに保持期間がある
- [ ] [静的チェック] `IngestFunction` と EventBridge ルールの両方に、失敗時の送り先がある
- [ ] [静的チェック] メールアドレス、アカウント ID、ARN がテンプレートに直接書かれていない

デプロイの後:

- [ ] [目視] テスト用のアラームの発火と復旧で、メールが 1 通ずつ届き、Incident に記録される
- [ ] [目視] トークンなしで API を呼ぶと `401` になり、データが返らない
- [ ] [目視] 画面から `401` を受け取ったとき、ブラウザが HTTP ステータスを読める (CORS ヘッダーが付いている)
- [ ] [目視] ログインすると、一覧と詳細が表示される
- [ ] [目視] 詳細画面の URL を直接開いても、画面が表示される
