# 04. API

本書は、画面が使う REST API を定める。レスポンスの型の正は [03. データモデル](03-data-model.md) とし、本書ではフィールドの意味を繰り返さない。

設計上のポイントは次の 4 つ。

1. **パスにバージョンを含める。** 業務データの API は `/api/v1` の下に置く。
2. **一覧は最初からページングできる形で返す。** 後から形を変えると、画面も作り直しになるためである。
3. **エラーは機械が判別できるコードを返す。** 画面はメッセージの文字列で分岐しない。
4. **Step 1 は読み取り専用とする。** メソッドは GET だけを使う。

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

後の Step で作る予定のもの:

| 操作 | 時期 |
|---|---|
| AI 分析の出力の JSON Schema を取得する | Step 3 |
| 再分析を依頼する | Step 3 |
| Incident の状態を変更する | Step 2 (Q-2 の認証を決めた後) |
| 原因候補の判定 (Feedback) を登録する | 未定 (Q-2 の認証を決めた後) |

予定の API は、作る Step の前に本書へ仕様を追記する。更新の API では、`version` による競合の検出も定める。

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
| `422` | `invalid_request` | クエリパラメータの値が不正。`next_token` が読み取れない場合と、取得時と違う `status` で使った場合も含む |
| `500` | `internal_error` | 想定外のエラー |

- FastAPI 標準のエラー形式 (`{"detail": ...}`) は返さない。
- `500` の `message` は固定の文にする。例外の内容はログにだけ出す。
- API Gateway が直接返すエラーは、この形にならない。例はタイムアウトや流量制限である。画面は、`code` を読めないエラーを `internal_error` と同じ扱いにする。
- OpenAPI にも、このエラー形式を載せる。画面のエラーの型も OpenAPI から生成するためである。

## CORS

CORS は、別のオリジンの画面から API を呼ぶことを許可する仕組みである。

- 許可するオリジンは `AISRE_CORS_ORIGINS` で指定する。複数ある場合はカンマで区切る。
- 既定値は `http://localhost:3000` とする。
- 許可するメソッドは GET だけとする。
- エラーのレスポンスにも CORS ヘッダーを付ける。ヘッダーがないと、画面が `code` を読めないためである。
- FastAPI の標準の動作では、想定外の例外による `500` に CORS ヘッダーが付かない。実装で付くようにする。

AWS での CORS の設定場所は、Step 2 の `06-infrastructure.md` で決める。

## 認証

Step 1 は認証なしとする。API はローカルでだけ動かす。

認証の方式 (Q-2) が決まるまで、API を AWS にデプロイしない。方式を決めたら、`401` と `403` の `code` を本書に追加する。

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
- [ ] [テスト] OpenAPI に定義されたメソッドが GET だけである (Step 1)
