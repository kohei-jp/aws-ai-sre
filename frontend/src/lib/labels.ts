export type LabelKind =
  | "status"
  | "severity"
  | "analysisStatus"
  | "alarmType"
  | "likelihood"
  | "risk"
  | "verdict"
  | "actor";

export function labelOf(kind: LabelKind, value: string): string {
  return `${kind}:${value}`;
}
