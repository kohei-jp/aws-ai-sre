---
paths:
  - "backend/**/*"
---

# backend のルール

- Python 3.13、パッケージ管理は uv (`backend/pyproject.toml`)。
- ruff で lint と format を行う (行長 100)。型ヒントは必須で、mypy で確認する。
- Pydantic v2 のモデルは `extra="forbid"` にする。
- 日時はタイムゾーン付き `datetime` を使い、UTC で保存する。
- ルートは `IncidentRepository` (Protocol) だけに依存する。boto3 をルートから直接呼ばない。
- AI の出力は、固定 JSON スキーマ (`AnalysisOutput`) で検証してから保存する。
- `app/models.py` を変えるときは、`docs/03-data-model.md` を同じ PR で先に更新する。frontend の型は OpenAPI から生成し直す (`docs/decisions.md` D-11)。
- テストは pytest で書く。API は `fastapi.testclient` で検証する。
