# 04. API

本書は、画面が使う REST API を定める。レスポンスの型の正は [03. データモデル](03-data-model.md) とし、本書ではフィールドの意味を繰り返さない。

設計上のポイントは次の 4 つ。

1. **パスにバージョンを含める。** 業務データの API は `/api/v1` の下に置く。
2. **一覧は最初からページングできる形で返す。** 後から形を変えると、画面も作り直しになるためである。
3. **エラーは機械が判別できるコードを返す。** 画面はメッセージの文字列で分岐しない。
4. **更新は Incident の状態の変更だけとする。** Step 1 は GET だけで、Step 2 で PATCH を 1 つ追加する。

## 共通のルール

| 項目 | ルール |
|---|---|
| ベース URL | ローカルは `http://localhost:8000`。画面には `NEXT_PUBLIC_API_BASE_URL` で渡す |
| 形式 | JSON (UTF-8) |
| フィールド名 | snake_case |
| 日時 | ISO 8601 の UTC。末尾は `Z`。JST への変換は画面が行う |
| 値がないフィールド | 省略せず `null` を返す |
| 未知のクエリパラメータ | 無視する |
| API 仕様 | FastAPI が生成する (`/openapi.json`)。画面の型はここから生成する ([decisions.md](decisions.md) D-11) |

### バージョンの扱い

- フィールドやエンドポイントの追加は、`v1` のまま行う。
- 列挙値 (`status` や `code` の値) の追加も、`v1` のまま行う。画面は、知らない値を受け取っても表示を続ける。
- フィールドの削除や型の変更は、互換性を壊す変更とみなす。その場合は `/api/v2` を作る。
- `/health` は監視用なので、バージョンを付けない。

## エンドポイント一覧

Step 1 で作るもの:

| メソッド | パス | 説明 |
|---|---|---|
| GET | `/health` | 稼働確認 |
| GET | `/api/v1/incidents` | Incident の一覧 (要約) |
| GET | `/api/v1/incidents/{incident_id}` | Incident の詳細 |

Step 2 で作るもの:

| メソッド | パス | 説明 |
|---|---|---|
| PATCH | `/api/v1/incidents/{incident_id}` | Incident の状態の変更 |

後の Step で作る予定のもの:

| 操作 | 時期 |
|---|---|
| AI 分析の出力の JSON Schema を取得する | Step 3 |
| 再分析を依頼する | Step 3 |
| 原因候補の判定 (Feedback) を登録する | 未定 |

予定の API は、作る Step の前に本書へ仕様を追記する。

## GET /health

API が動いていることを確かめる。データソースへの接続は確認しない。

レスポンス `200`:

```json
{ "status": "ok", "data_source": "mock" }
```

`data_source` は `AISRE_DATA_SOURCE` の値を返す。

## GET /api/v1/incidents

Incident の要約を新しい順に返す。

### クエリパラメータ

| 名前 | 型 | 既定値 | 説明 |
|---|---|---|---|
| `status` | IncidentStatus | なし (全件) | 対応状況で絞り込む。指定できる値は 1 つ |
| `limit` | integer | `20` | 1 ページの最大件数。1 以上 100 以下 |
| `next_token` | string | なし (先頭から) | 前回のレスポンスで受け取った値 |

### レスポンス

`200`:

| フィールド | 型 | 説明 |
|---|---|---|
| `items` | IncidentSummary[] | Incident の要約。0 件なら空配列 |
| `next_token` | string \| null | 続きを取得するための値。最後のページでは null |

```json
{
  "items": [
    {
      "id": "01JF3Q8Z5N6V7W8X9Y0ZABCDEF",
      "display_id": "INC-20261213-CDEF",
      "title": "ALB 5xx 増加 (shop-prod-alb)",
      "status": "open",
      "severity": "critical",
      "scenario": "alb_5xx_increase",
      "analysis_status": "succeeded",
      "conclusion": "identified",
      "top_cause": "直近のデプロイ (shop-api:42) の環境変数の設定漏れ",
      "top_cause_likelihood": "likely",
      "recovered_at": null,
      "fired_count": 1,
      "last_fired_at": "2026-12-13T01:08:00Z",
      "confirmed_root_cause": null,
      "detected_at": "2026-12-13T01:08:00Z",
      "updated_at": "2026-12-13T01:11:30Z"
    }
  ],
  "next_token": null
}
```

### 並び順

- `detected_at` の新しい順に並べる。
- `detected_at` が同じときは、`id` の降順に並べる。

### ページング

- `next_token` は、前のページの最後の Incident の位置 (`detected_at` と `id`) を表す。件数では表さない。途中で新しい Incident が増えても、重複や漏れを出さないためである。
- `next_token` の中身は公開しない。画面は値を解釈せず、そのまま次のリクエストに渡す。
- 続きを取得するときは、最初と同じ `status` を指定する。`status` が違えば `invalid_request` を返す。
- 続きの有無は `next_token` だけで判断する。`items` の件数では判断しない。
- `next_token` があっても、次のページが 0 件になることがある。Step 2 で使う DynamoDB の仕様に合わせるためである。
- 全体の件数は返さない。DynamoDB では、件数を数えるために全件の読み取りが必要になるためである。

ページングの処理は `IncidentRepository` の実装が受け持つ。Step 1 のモックも同じ形で動かす。

## GET /api/v1/incidents/{incident_id}

Incident の詳細を返す。画面の詳細表示に必要な情報を、この 1 回の呼び出しで取得できる。

| パスパラメータ | 型 | 説明 |
|---|---|---|
| `incident_id` | string (ULID) | Incident の `id`。`display_id` は使えない |

- レスポンス `200` は [Incident](03-data-model.md#incident) をそのまま返す。
- 分析が `pending` / `running` / `failed` の Incident も `200` を返す。分析の失敗は `analysis.error` で表す。
- 該当する Incident がなければ `404` を返す。ID の形式が ULID でない場合も同じ扱いとする。

## PATCH /api/v1/incidents/{incident_id}

Incident の状態を変える。閉じ忘れた Incident に、後の障害が追記されるのを防ぐ (D-25)。

リクエスト:

```json
{ "status": "resolved", "version": 3 }
```

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `status` | IncidentStatus | ○ | 変更後の状態。3 つの状態の間は、どの向きにも変えられる |
| `version` | integer | ○ | 画面が表示している Incident の `version` |

レスポンス `200` は、変更後の [Incident](03-data-model.md#incident) を返す。

- `version` を 1 増やし、`updated_at` を更新する。
- `resolved_at` は [IncidentStatus](03-data-model.md#incidentstatus) の規則に従う。
- `timeline` に `status_changed` を足す。`actor` は `user` とする。
- 保存済みの `version` と違えば、`409` を返して何も変えない。画面は取得し直してから、もう一度操作してもらう。
- 今と同じ状態を指定したら、`version` を確かめずに今の Incident をそのまま返す。二重に押しても、記録が増えないようにするためである。
- 未知のフィールドを含むリクエストは、`422` とする。

モックでも同じ動きにする。変更はメモリにだけ持ち、再起動すると元に戻る。

## エラー

アプリ (FastAPI) が返すエラーは、すべて次の形にそろえる。

```json
{
  "error": {
    "code": "incident_not_found",
    "message": "Incident not found."
  }
}
```

| フィールド | 説明 |
|---|---|
| `code` | エラーの種類。画面はこの値で表示を分ける |
| `message` | 開発者向けの英語の説明。画面にはそのまま表示しない |

`code` の値:

| ステータス | code | 条件 |
|---|---|---|
| `404` | `incident_not_found` | 該当する Incident がない |
| `404` | `not_found` | 存在しないパスを呼んだ |
| `405` | `method_not_allowed` | 対応していないメソッドを使った |
| `409` | `version_conflict` | 取得した後に、別の更新があった |
| `422` | `invalid_request` | クエリパラメータかリクエスト本文の値が不正。`next_token` が読み取れない場合と、取得時と違う `status` で使った場合も含む |
| `500` | `internal_error` | 想定外のエラー |

- FastAPI 標準のエラー形式 (`{"detail": ...}`) は返さない。
- `500` の `message` は固定の文にする。例外の内容はログにだけ出す。
- API Gateway が直接返すエラーは、この形にならない。例は認証の失敗、タイムアウト、流量制限である。画面は、`code` を読めないエラーを `internal_error` と同じ扱いにする。
- OpenAPI にも、このエラー形式を載せる。画面のエラーの型も OpenAPI から生成するためである。

## CORS

CORS は、別のオリジンの画面から API を呼ぶことを許可する仕組みである。

- 許可するオリジンは `AISRE_CORS_ORIGINS` で指定する。複数ある場合はカンマで区切る。
- 既定値は `http://localhost:3000` とする。
- 許可するメソッドは GET と PATCH とする。PATCH は Step 2 で加える。
- 許可するヘッダーは `Authorization` と `Content-Type` とする。
- エラーのレスポンスにも CORS ヘッダーを付ける。ヘッダーがないと、画面が `code` を読めないためである。
- FastAPI の標準の動作では、想定外の例外による `500` に CORS ヘッダーが付かない。実装で付くようにする。

AWS では、CORS を API Gateway に設定する ([06. インフラ・IAM](06-infrastructure.md#api-の公開))。

## 認証

ローカルでは認証なしとする。

AWS では、API Gateway がトークンを確かめる ([06. インフラ・IAM](06-infrastructure.md#認証))。認証なしの API は AWS に公開しない。

- 画面は、`Authorization: Bearer <アクセストークン>` を付けて呼ぶ。
- トークンがない場合や期限切れの場合は `401`、スコープが足りない場合は `403` になる。
- どちらも API Gateway が返すため、`code` は付かない。画面は HTTP ステータスで見分ける。

## 受け入れ条件

各条件の先頭に確認方法を示す。

一覧:

- [ ] [テスト] `GET /api/v1/incidents` が、`items` と `next_token` を持つ JSON を返す
- [ ] [テスト] `items` の各要素が `IncidentSummary` のフィールドだけを持つ
- [ ] [テスト] `items` が `detected_at` の新しい順に並ぶ。同じ時刻なら `id` の降順に並ぶ
- [ ] [テスト] `status` を指定すると、その状態の Incident だけが返る
- [ ] [テスト] 該当する Incident が 0 件なら、`200` で空の `items` が返る
- [ ] [テスト] `limit` を省略すると、最大 20 件が返る
- [ ] [テスト] `limit=1` で `next_token` をたどると、全件を重複も漏れもなく取得できる
- [ ] [テスト] 最後のページの `next_token` が null になる
- [ ] [テスト] ページの取得の間に新しい Incident が増えても、続きのページに重複と漏れがない
- [ ] [テスト] 未知のクエリパラメータを付けても、`200` で返る

詳細:

- [ ] [テスト] `GET /api/v1/incidents/{incident_id}` が、`Incident` の全フィールドを返す
- [ ] [テスト] 値がないフィールドが、省略されず null で返る
- [ ] [テスト] 日時が UTC で、末尾が `Z` の形式で返る
- [ ] [テスト] 分析が `failed` の Incident も `200` で返る
- [ ] [テスト] 存在しない ID と、ULID でない ID は、`404` と `incident_not_found` になる

状態の変更:

- [ ] [テスト] 状態を変えると、変更後の Incident が返り、`version` が 1 増える
- [ ] [テスト] `resolved` にすると `resolved_at` が入り、別の状態に戻すと null になる
- [ ] [テスト] `timeline` に `status_changed` が 1 件足される
- [ ] [テスト] API Gateway が渡す利用者の ID が `actor_id` に入り、ローカルでは null になる
- [ ] [テスト] `version` が違うと、`409` と `version_conflict` になり、データが変わらない
- [ ] [テスト] 今と同じ状態を指定すると、`200` で返り、`version` と `timeline` が変わらない
- [ ] [テスト] 存在しない ID は、`404` と `incident_not_found` になる
- [ ] [テスト] 定義外の状態、`version` の省略、未知のフィールドは、`422` と `invalid_request` になる

エラー:

- [ ] [テスト] `status` が定義外の値だと、`422` と `invalid_request` になる
- [ ] [テスト] `limit` が 0、101、数値以外のいずれかだと、`422` と `invalid_request` になる
- [ ] [テスト] `next_token` が読み取れない値だと、`422` と `invalid_request` になる
- [ ] [テスト] `next_token` を取得時と違う `status` で使うと、`422` と `invalid_request` になる
- [ ] [テスト] 存在しないパスは、`404` と `not_found` になる
- [ ] [テスト] 対応していないメソッドは、`405` と `method_not_allowed` になる
- [ ] [テスト] 想定外の例外は `500` と `internal_error` になり、本文に例外の内容を含まない

共通:

- [ ] [テスト] `GET /health` が `status` と `data_source` を返す
- [ ] [テスト] 許可したオリジンには、`200` と `500` のどちらでも CORS ヘッダーが付く
- [ ] [テスト] 許可していないオリジンには、CORS ヘッダーが付かない
- [ ] [テスト] OpenAPI のエラーの型が、本書のエラー形式になっている
- [ ] [テスト] OpenAPI に定義されたメソッドが、GET と、状態を変える PATCH だけである
