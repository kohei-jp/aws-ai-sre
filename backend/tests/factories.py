"""検証を通る Incident のデータ。各テストは一部だけを変えて、1 つのルールを確かめる。"""

from typing import Any

ACCOUNT_ID = "123456789012"
REGION = "ap-northeast-1"
ALB_NAME = "app/shop-prod-alb/0123456789abcdef"
ALB_ARN = f"arn:aws:elasticloadbalancing:{REGION}:{ACCOUNT_ID}:loadbalancer/{ALB_NAME}"
ALARM_ARN = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT_ID}:alarm:shop-prod-alb-5xx"


def resource_data() -> dict[str, Any]:
    return {
        "resource_type": "AWS::ElasticLoadBalancingV2::LoadBalancer",
        "resource_id": ALB_ARN,
        "name": "shop-prod-alb",
        "account_id": ACCOUNT_ID,
        "region": REGION,
    }


def evidence_data(evidence_id: str, evidence_type: str) -> dict[str, Any]:
    specific: dict[str, dict[str, Any]] = {
        "metric": {
            "namespace": "AWS/ApplicationELB",
            "metric_name": "HTTPCode_Target_5XX_Count",
            "dimensions": {"LoadBalancer": ALB_NAME},
            "stat": "Sum",
            "unit": "Count",
            "datapoints": [{"timestamp": "2026-12-13T01:05:00Z", "value": 412.0}],
        },
        "log": {
            "log_group": "/ecs/shop-api",
            "query": "filter level = 'ERROR'",
            "lines": [{"timestamp": "2026-12-13T01:05:10Z", "message": "KeyError: PAYMENT_URL"}],
        },
        "cloudtrail_event": {
            "event_name": "UpdateService",
            "event_source": "ecs.amazonaws.com",
            "event_id": "00000000-0000-4000-8000-000000000001",
            "user_identity": f"arn:aws:sts::{ACCOUNT_ID}:assumed-role/deploy/ci",
            "resources": [f"arn:aws:ecs:{REGION}:{ACCOUNT_ID}:service/shop/shop-api"],
            "request_parameters": {"taskDefinition": "shop-api:42", "forceNewDeployment": False},
        },
        "resource_state": {
            "resource": resource_data(),
            "state": {"State": "active"},
        },
    }
    return {
        "id": evidence_id,
        "type": evidence_type,
        "title": "title",
        "summary": "summary",
        "source": "source",
        "observed_at": "2026-12-13T01:05:00Z",
        "console_url": None,
        **specific[evidence_type],
    }


def cause_data(
    cause_id: str, likelihood: str = "likely", confidence: float = 0.8
) -> dict[str, Any]:
    return {
        "id": cause_id,
        "title": f"title of {cause_id}",
        "description": "description",
        "confidence": confidence,
        "likelihood": likelihood,
        "evidence_ids": ["EV-1"],
    }


def action_data(action_id: str) -> dict[str, Any]:
    return {
        "id": action_id,
        "title": "title",
        "description": "description",
        "priority": 1,
        "risk": "requires_approval",
        "related_cause_ids": ["C-1"],
    }


def trigger_data(alarm_type: str = "metric") -> dict[str, Any]:
    empty = dict.fromkeys(["namespace", "metric_name", "expression", "threshold", "comparison"])
    by_type: dict[str, dict[str, Any]] = {
        "metric": {
            "namespace": "AWS/ApplicationELB",
            "metric_name": "HTTPCode_Target_5XX_Count",
            "threshold": 50.0,
            "comparison": "GreaterThanThreshold",
        },
        "metric_math": {
            "expression": "100 * errors / requests",
            "threshold": 5.0,
            "comparison": "GreaterThanThreshold",
        },
        "anomaly_detection": {
            "expression": "ANOMALY_DETECTION_BAND(m1, 2)",
            "comparison": "GreaterThanUpperThreshold",
        },
        "composite": {"expression": "ALARM(a) AND ALARM(b)"},
        "log": {
            "expression": "filter level = 'ERROR' | stats count(*)",
            "threshold": 10.0,
            "comparison": "GreaterThanThreshold",
        },
    }
    return {
        "alarm_name": "shop-prod-alb-5xx",
        "alarm_arn": ALARM_ARN,
        "alarm_type": alarm_type,
        "state_changed_at": "2026-12-13T01:08:00Z",
        "reason": "Threshold Crossed",
        "recovered_at": None,
        "fired_count": 1,
        "last_fired_at": "2026-12-13T01:08:00Z",
        **empty,
        **by_type[alarm_type],
    }


def incident_data() -> dict[str, Any]:
    """対応中で、分析が原因を特定した Incident。他のデータの元になる。"""
    return {
        "id": "01JF3Q8Z5N6V7W8X9Y0ZABCDEF",
        "display_id": "INC-20261213-CDEF",
        "schema_version": 1,
        "version": 3,
        "title": "ALB 5xx 増加 (shop-prod-alb)",
        "status": "open",
        "severity": "critical",
        "scenario": "alb_5xx_increase",
        "account_id": ACCOUNT_ID,
        "region": REGION,
        "dedup_key": ALARM_ARN,
        "trigger": trigger_data(),
        "impact": {
            "summary": "summary",
            "affected_resources": [resource_data()],
            "started_at": "2026-12-13T01:04:00Z",
            "ended_at": None,
            "peak_error_rate_percent": 18.4,
            "estimated_failed_requests": 3120,
        },
        "investigation_window": {
            "start": "2026-12-13T00:08:00Z",
            "end": "2026-12-13T01:10:00Z",
        },
        "timeline": [
            {
                "at": "2026-12-13T01:08:00Z",
                "kind": "alarm_triggered",
                "summary": "summary",
                "actor": "system",
                "actor_id": None,
                "evidence_ids": ["EV-1"],
            }
        ],
        "evidence": [
            evidence_data("EV-1", "metric"),
            evidence_data("EV-2", "log"),
            evidence_data("EV-3", "cloudtrail_event"),
            evidence_data("EV-4", "resource_state"),
        ],
        "analysis": {
            "status": "succeeded",
            "analyzer": "mock",
            "model_id": None,
            "started_at": "2026-12-13T01:08:30Z",
            "finished_at": "2026-12-13T01:11:30Z",
            "conclusion": "identified",
            "summary": "summary",
            "cause_candidates": [
                cause_data("C-1", "likely", 0.8),
                cause_data("C-2", "possible", 0.4),
                cause_data("C-3", "ruled_out", 0.1),
            ],
            "recommended_actions": [action_data("A-1")],
            "open_questions": ["question"],
            "error": None,
        },
        "feedback": {
            "cause_verdicts": [
                {
                    "cause_id": "C-1",
                    "verdict": "correct",
                    "comment": None,
                    "judged_at": "2026-12-13T03:00:00Z",
                }
            ],
            "confirmed_root_cause": None,
        },
        "detected_at": "2026-12-13T01:08:00Z",
        "created_at": "2026-12-13T01:08:05Z",
        "updated_at": "2026-12-13T03:00:00Z",
        "resolved_at": None,
    }


def incident_with_analysis(status: str) -> dict[str, Any]:
    """分析が成功していない Incident。status には succeeded 以外を渡す。"""
    data = incident_data()
    data["analysis"] |= {
        "status": status,
        "conclusion": None,
        "summary": None,
        "cause_candidates": [],
        "recommended_actions": [],
        "open_questions": [],
        "error": "Timed out" if status == "failed" else None,
    }
    data["investigation_window"]["end"] = None
    data["feedback"]["cause_verdicts"] = []
    return data


def not_supported_incident() -> dict[str, Any]:
    """分析の対象外の Incident。"""
    return incident_with_analysis("not_supported") | {"scenario": "other"}


def inconclusive_incident() -> dict[str, Any]:
    data = incident_data()
    data["analysis"] |= {
        "conclusion": "inconclusive",
        "cause_candidates": [],
        "recommended_actions": [],
    }
    data["feedback"]["cause_verdicts"] = []
    return data
