// 生成された型に、画面で使う名前を付ける (D-11)。
import type { components } from "./api-types.gen";

type Schemas = components["schemas"];

export type Incident = Schemas["Incident"];
export type IncidentPage = Schemas["IncidentPage"];
export type IncidentSummary = Schemas["IncidentSummary"];
export type AlarmTrigger = Schemas["AlarmTrigger"];
export type Analysis = Schemas["Analysis"];
export type CauseCandidate = Schemas["CauseCandidate"];
export type CauseVerdict = Schemas["CauseVerdict"];
export type RecommendedAction = Schemas["RecommendedAction"];
export type TimelineEvent = Schemas["TimelineEvent"];
export type Evidence = Incident["evidence"][number];
export type MetricEvidence = Schemas["MetricEvidence"];
export type ErrorCode = Schemas["ErrorCode"];

export type IncidentStatus = Schemas["IncidentStatus"];
export type Severity = Schemas["Severity"];
export type AnalysisStatus = Schemas["AnalysisStatus"];
export type AlarmType = Schemas["AlarmType"];
export type Likelihood = Schemas["Likelihood"];
export type ActionRisk = Schemas["ActionRisk"];
export type Verdict = Schemas["Verdict"];
export type Actor = Schemas["Actor"];
