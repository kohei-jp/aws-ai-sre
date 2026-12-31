import type {
  ActionRisk,
  Actor,
  AlarmType,
  AnalysisStatus,
  IncidentStatus,
  Likelihood,
  Severity,
  Verdict,
} from "./types";

const status: Record<IncidentStatus, string> = {
  open: "対応中",
  mitigated: "影響収束",
  resolved: "解決済み",
};
const severity: Record<Severity, string> = {
  critical: "緊急",
  high: "高",
  medium: "中",
  low: "低",
};
const analysisStatus: Record<AnalysisStatus, string> = {
  pending: "分析待ち",
  running: "分析中",
  succeeded: "分析完了",
  failed: "分析失敗",
  not_supported: "分析対象外",
};
const alarmType: Record<AlarmType, string> = {
  metric: "メトリクス",
  metric_math: "計算式",
  anomaly_detection: "異常検知",
  composite: "複合",
  log: "ログ",
};
const likelihood: Record<Likelihood, string> = {
  likely: "有力",
  possible: "可能性あり",
  ruled_out: "否定",
};
const risk: Record<ActionRisk, string> = {
  read_only: "確認のみ",
  requires_approval: "承認が必要",
};
const verdict: Record<Verdict, string> = {
  correct: "正しい",
  incorrect: "誤り",
  unsure: "判断できない",
};
const actor: Record<Actor, string> = { system: "システム", ai: "AI", user: "人" };

const LABELS = { status, severity, analysisStatus, alarmType, likelihood, risk, verdict, actor };

export type LabelKind = keyof typeof LABELS;

/** API は列挙値を予告なく増やせる。知らない値は、エラーにせずそのまま返す。 */
export function labelOf(kind: LabelKind, value: string): string {
  const labels: Record<string, string> = LABELS[kind];
  return Object.hasOwn(labels, value) ? (labels[value] ?? value) : value;
}
