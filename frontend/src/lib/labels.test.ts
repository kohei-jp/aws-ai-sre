import { expect, it } from "vitest";

import { labelOf, type LabelKind } from "./labels";

// docs/05-ui.md「列挙値の表示名」
const EXPECTED: Record<LabelKind, Record<string, string>> = {
  status: { open: "対応中", mitigated: "影響収束", resolved: "解決済み" },
  severity: { critical: "緊急", high: "高", medium: "中", low: "低" },
  analysisStatus: {
    pending: "分析待ち",
    running: "分析中",
    succeeded: "分析完了",
    failed: "分析失敗",
    not_supported: "分析対象外",
  },
  alarmType: {
    metric: "メトリクス",
    metric_math: "計算式",
    anomaly_detection: "異常検知",
    composite: "複合",
    log: "ログ",
  },
  likelihood: { likely: "有力", possible: "可能性あり", ruled_out: "否定" },
  risk: { read_only: "確認のみ", requires_approval: "承認が必要" },
  verdict: { correct: "正しい", incorrect: "誤り", unsure: "判断できない" },
  actor: { system: "システム", ai: "AI", user: "人" },
};

it.each(Object.entries(EXPECTED))("%s の表示名が設計書と一致する", (kind, labels) => {
  for (const [value, label] of Object.entries(labels)) {
    expect(labelOf(kind as LabelKind, value)).toBe(label);
  }
});

it.each(["brand_new", "toString"])("知らない値 %s はそのまま表示する", (value) => {
  expect(labelOf("status", value)).toBe(value);
});
