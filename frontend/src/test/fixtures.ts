import type { Incident, IncidentSummary } from "@/lib/types";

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

const RESOURCE = {
  resource_type: "AWS::ElasticLoadBalancingV2::LoadBalancer",
  resource_id:
    "arn:aws:elasticloadbalancing:ap-northeast-1:123456789012:loadbalancer/app/shop-prod-alb/0123456789abcdef",
  name: "shop-prod-alb",
  account_id: "123456789012",
  region: "ap-northeast-1",
};

/** 4 種類の証拠と、3 種類の確からしさの原因候補を持つ、分析に成功した Incident。 */
export function makeIncident(overrides: Partial<Incident> = {}): Incident {
  return {
    id: "01JF3Q8Z5N6V7W8X9Y0ZABCDEF",
    display_id: "INC-20261213-CDEF",
    schema_version: 1,
    version: 3,
    title: "ALB 5xx 増加 (shop-prod-alb)",
    status: "open",
    severity: "critical",
    scenario: "alb_5xx_increase",
    account_id: "123456789012",
    region: "ap-northeast-1",
    dedup_key: "dedup-key-value",
    trigger: {
      alarm_name: "shop-prod-alb-5xx",
      alarm_arn: "arn:aws:cloudwatch:ap-northeast-1:123456789012:alarm:shop-prod-alb-5xx",
      alarm_type: "metric",
      namespace: "AWS/ApplicationELB",
      metric_name: "HTTPCode_Target_5XX_Count",
      expression: null,
      threshold: 50,
      comparison: "GreaterThanThreshold",
      state_changed_at: "2026-12-13T01:08:00Z",
      reason: "Threshold Crossed",
      recovered_at: "2026-12-13T01:30:00Z",
    },
    impact: {
      summary: "購入 API の一部が失敗した",
      affected_resources: [RESOURCE],
      started_at: "2026-12-13T01:05:00Z",
      ended_at: "2026-12-13T01:29:00Z",
      peak_error_rate_percent: 18.4,
      estimated_failed_requests: 3120,
    },
    investigation_window: { start: "2026-12-13T00:08:00Z", end: "2026-12-13T01:10:00Z" },
    timeline: [
      {
        at: "2026-12-13T01:02:00Z",
        kind: "change_detected",
        summary: "サービスが更新された",
        actor: "system",
        evidence_ids: ["EV-2"],
      },
      {
        at: "2026-12-13T01:11:00Z",
        kind: "analysis_succeeded",
        summary: "原因候補を提示した",
        actor: "ai",
        evidence_ids: [],
      },
    ],
    evidence: [
      {
        id: "EV-1",
        type: "metric",
        title: "5xx の急増",
        summary: "10:05 から増えた",
        source: "CloudWatch Metrics",
        observed_at: "2026-12-13T01:05:00Z",
        console_url: "https://console.example.com/metrics",
        namespace: "AWS/ApplicationELB",
        metric_name: "HTTPCode_Target_5XX_Count",
        dimensions: { LoadBalancer: "app/shop-prod-alb/0123456789abcdef" },
        stat: "Sum",
        unit: "Count",
        datapoints: [
          { timestamp: "2026-12-13T01:04:00Z", value: 3 },
          { timestamp: "2026-12-13T01:07:00Z", value: 1412 },
          { timestamp: "2026-12-13T01:09:00Z", value: 388 },
        ],
      },
      {
        id: "EV-2",
        type: "cloudtrail_event",
        title: "サービスの更新",
        summary: "増加の 3 分前",
        source: "CloudTrail",
        observed_at: "2026-12-13T01:02:00Z",
        console_url: null,
        event_name: "UpdateService",
        event_source: "ecs.amazonaws.com",
        event_id: "event-id-1",
        user_identity: "deploy-role/ci",
        resources: ["service/shop-api"],
        request_parameters: { taskDefinition: "shop-api:42" },
      },
      {
        id: "EV-3",
        type: "log",
        title: "例外の多発",
        summary: "新しいタスクだけで発生",
        source: "CloudWatch Logs",
        observed_at: "2026-12-13T01:05:03Z",
        console_url: null,
        log_group: "/ecs/shop-api",
        query: "filter @message like /ERROR/",
        lines: [{ timestamp: "2026-12-13T01:05:03Z", message: "KeyError: PAYMENT_API_URL" }],
      },
      {
        id: "EV-4",
        type: "resource_state",
        title: "ターゲットの状態",
        summary: "すべて正常",
        source: "DescribeTargetHealth",
        observed_at: "2026-12-13T01:09:00Z",
        console_url: null,
        resource: { ...RESOURCE, name: "shop-api-tg" },
        state: { healthy: "4" },
      },
    ],
    analysis: {
      status: "succeeded",
      analyzer: "mock",
      model_id: null,
      started_at: "2026-12-13T01:08:10Z",
      finished_at: "2026-12-13T01:11:00Z",
      conclusion: "identified",
      summary: "デプロイが原因の可能性が高い",
      cause_candidates: [
        {
          id: "C-1",
          title: "環境変数の設定漏れ",
          description: "新しいタスクで例外が出ている",
          confidence: 0.876,
          likelihood: "likely",
          evidence_ids: ["EV-1", "EV-2", "EV-3"],
        },
        {
          id: "C-2",
          title: "決済 API の障害",
          description: "可能性は残る",
          confidence: 0.321,
          likelihood: "possible",
          evidence_ids: ["EV-3"],
        },
        {
          id: "C-3",
          title: "ターゲットの異常",
          description: "すべて正常だった",
          confidence: 0.054,
          likelihood: "ruled_out",
          evidence_ids: ["EV-4"],
        },
      ],
      recommended_actions: [
        {
          id: "A-1",
          title: "差分を確認する",
          description: "環境変数を比べる",
          priority: 1,
          risk: "read_only",
          related_cause_ids: ["C-1"],
        },
        {
          id: "A-2",
          title: "前の版に戻す",
          description: "差分で確認できた場合",
          priority: 2,
          risk: "requires_approval",
          related_cause_ids: [],
        },
      ],
      open_questions: ["設定が外れた経緯"],
      error: null,
    },
    feedback: { cause_verdicts: [], confirmed_root_cause: null },
    detected_at: "2026-12-13T01:08:00Z",
    created_at: "2026-12-13T01:08:05Z",
    updated_at: "2026-12-13T01:12:00Z",
    resolved_at: null,
    ...overrides,
  };
}

/** 分析が成功していない Incident。 */
export function makeUnanalyzedIncident(
  status: "pending" | "running" | "failed",
  overrides: Partial<Incident> = {},
): Incident {
  const incident = makeIncident(overrides);
  return {
    ...incident,
    analysis: {
      ...incident.analysis,
      status,
      conclusion: null,
      summary: null,
      cause_candidates: [],
      recommended_actions: [],
      open_questions: [],
      error: status === "failed" ? "AI の応答がなかった" : null,
    },
  };
}
