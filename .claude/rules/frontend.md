---
paths:
  - "frontend/**/*"
---

# frontend のルール

- TypeScript strict を使う。`any` は使わない。
- ESLint と Prettier に従う。
- データ取得は `src/lib/api.ts` に集約する。コンポーネントから直接 `fetch` しない。
- `src/lib/api-types.gen.ts` は OpenAPI からの自動生成なので、手で編集しない。画面で使う型は `src/lib/types.ts` で名前を付けて再エクスポートする (`docs/decisions.md` D-11)。
- 静的エクスポートで配信する (`docs/decisions.md` D-13)。Server Components でのデータ取得、API Routes、動的ルート (`[id]`) は使わない。
- 表示用の日時は JST に変換する。
