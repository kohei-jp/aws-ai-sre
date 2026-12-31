import type { IncidentSummary } from "@/lib/types";

export function makeSummary(overrides: Partial<IncidentSummary> = {}): IncidentSummary {
  return {
    id: "01JF3Q8Z5N6V7W8X9Y0ZABCDEF",
    display_id: "INC-20261213-CDEF",
    title: "ALB 5xx 増加 (shop-prod-alb)",
    status: "open",
    severity: "critical",
    scenario: "alb_5xx_increase",
    analysis_status: "succeeded",
    conclusion: "identified",
    top_cause: "環境変数の設定漏れ",
    top_cause_likelihood: "likely",
    detected_at: "2026-12-13T01:08:00Z",
    updated_at: "2026-12-13T01:11:30Z",
    ...overrides,
  };
}
