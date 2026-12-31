"""docs/06-infrastructure.md「アラームの取込」の受け入れ条件。"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.ingest.incident import UnsupportedAlarmError, new_incident
from app.models import Incident
from tests.alarm_events import CONFIGURATIONS, alarm_event, expression_query, metric_query
from tests.factories import ACCOUNT_ID, ALARM_ARN, ALB_ARN, REGION

if TYPE_CHECKING:
    from mypy_boto3_cloudwatch import CloudWatchClient

NAME = "shop-prod-alb-5xx"
NOW = datetime(2026, 12, 13, 1, 8, 5, tzinfo=UTC)
FIRED_AT = datetime(2026, 12, 13, 1, 8, 0, 989000, tzinfo=UTC)


@pytest.fixture
def cloudwatch() -> "Iterator[CloudWatchClient]":
    with mock_aws():
        yield boto3.client("cloudwatch", region_name=REGION)


def put_alarm(client: "CloudWatchClient", tags: dict[str, str] | None = None) -> None:
    client.put_metric_alarm(
        AlarmName=NAME,
        Namespace="AWS/ApplicationELB",
        MetricName="HTTPCode_Target_5XX_Count",
        Statistic="Sum",
        Period=60,
        EvaluationPeriods=1,
        Threshold=30.0,
        ComparisonOperator="GreaterThanOrEqualToThreshold",
        Tags=[{"Key": key, "Value": value} for key, value in (tags or {}).items()],
    )


def build(client: "CloudWatchClient", event: dict[str, Any] | None = None) -> Incident:
    parsed = AlarmEvent.model_validate(event or alarm_event())
    return new_incident(parsed, AlarmReader(client), NOW)


def fail(monkeypatch: pytest.MonkeyPatch, client: "CloudWatchClient", method: str) -> None:
    def denied(**_: object) -> None:
        raise ClientError({"Error": {"Code": "AccessDenied", "Message": "denied"}}, method)

    monkeypatch.setattr(client, method, denied)


def test_alb_5xx_alarm_makes_an_incident_with_the_initial_values(
    cloudwatch: "CloudWatchClient",
) -> None:
    put_alarm(cloudwatch, {"aisre:severity": "high"})

    incident = build(cloudwatch)

    assert incident.model_dump(exclude={"id", "display_id"}) == {
        "schema_version": 1,
        "version": 1,
        "title": "ALB 5xx 増加 (shop-prod-alb)",
        "status": "open",
        "severity": "high",
        "scenario": "alb_5xx_increase",
        "account_id": ACCOUNT_ID,
        "region": REGION,
        "dedup_key": ALARM_ARN,
        "trigger": {
            "alarm_name": NAME,
            "alarm_arn": ALARM_ARN,
            "alarm_type": "metric",
            "namespace": "AWS/ApplicationELB",
            "metric_name": "HTTPCode_Target_5XX_Count",
            "expression": None,
            "threshold": 30.0,
            "comparison": "GreaterThanOrEqualToThreshold",
            "state_changed_at": FIRED_AT,
            "reason": "Threshold Crossed",
            "recovered_at": None,
            "fired_count": 1,
            "last_fired_at": FIRED_AT,
        },
        "impact": {
            "summary": f"アラーム {NAME} が発火しました。影響の範囲は未調査です。",
            "affected_resources": [
                {
                    "resource_type": "AWS::ElasticLoadBalancingV2::LoadBalancer",
                    "resource_id": ALB_ARN,
                    "name": "shop-prod-alb",
                    "account_id": ACCOUNT_ID,
                    "region": REGION,
                }
            ],
            "started_at": FIRED_AT,
            "ended_at": None,
            "peak_error_rate_percent": None,
            "estimated_failed_requests": None,
        },
        "investigation_window": {
            "start": datetime(2026, 12, 13, 0, 8, 0, 989000, tzinfo=UTC),
            "end": None,
        },
        "timeline": [
            {
                "at": FIRED_AT,
                "kind": "alarm_triggered",
                "summary": f"アラーム {NAME} が ALARM になった",
                "actor": "system",
                "actor_id": None,
                "evidence_ids": [],
            }
        ],
        "evidence": [],
        "analysis": {
            "status": "pending",
            "analyzer": "bedrock",
            "model_id": None,
            "started_at": None,
            "finished_at": None,
            "conclusion": None,
            "summary": None,
            "cause_candidates": [],
            "recommended_actions": [],
            "open_questions": [],
            "error": None,
        },
        "feedback": {"cause_verdicts": [], "confirmed_root_cause": None},
        "detected_at": FIRED_AT,
        "created_at": NOW,
        "updated_at": NOW,
        "resolved_at": None,
    }


def test_every_incident_gets_its_own_id(cloudwatch: "CloudWatchClient") -> None:
    assert build(cloudwatch).id != build(cloudwatch).id


@pytest.mark.parametrize(
    ("alarm_type", "expression"),
    [
        ("metric", None),
        ("metric_math", "100 * m1 / m2"),
        ("anomaly_detection", "ANOMALY_DETECTION_BAND(m1, 2)"),
        ("composite", "ALARM(a) OR ALARM(b)"),
        ("log", "fields @message | filter @message like /ERROR/\ncount(*)"),
    ],
)
def test_alarm_type_is_read_from_the_configuration(
    cloudwatch: "CloudWatchClient", alarm_type: str, expression: str | None
) -> None:
    trigger = build(cloudwatch, alarm_event(CONFIGURATIONS[alarm_type])).trigger

    assert (trigger.alarm_type, trigger.expression) == (alarm_type, expression)


@pytest.mark.parametrize(
    "configuration",
    [
        {"description": "no metrics"},
        {"metrics": [metric_query("HTTPCode_Target_5XX_Count", return_data=False)]},
    ],
)
def test_unknown_configuration_is_an_error(
    cloudwatch: "CloudWatchClient", configuration: dict[str, Any]
) -> None:
    with pytest.raises(UnsupportedAlarmError):
        build(cloudwatch, alarm_event(configuration))


def test_log_alarm_takes_the_threshold_from_the_event(cloudwatch: "CloudWatchClient") -> None:
    trigger = build(cloudwatch, alarm_event(CONFIGURATIONS["log"])).trigger

    assert (trigger.threshold, trigger.comparison) == (10.0, "GreaterThanThreshold")


@pytest.mark.parametrize(
    "configuration",
    [
        {"metrics": [metric_query("CPUUtilization", namespace="AWS/ECS", dimensions={})]},
        {"metrics": [metric_query("HTTPCode_Target_4XX_Count")]},
        {"metrics": [metric_query("HTTPCode_Target_5XX_Count", namespace="Custom")]},
        CONFIGURATIONS["composite"],
        CONFIGURATIONS["log"],
    ],
)
def test_other_alarms_are_recorded_as_not_supported(
    cloudwatch: "CloudWatchClient", configuration: dict[str, Any]
) -> None:
    incident = build(cloudwatch, alarm_event(configuration))

    assert incident.scenario == "other"
    assert incident.analysis.status == "not_supported"
    assert incident.title == NAME


@pytest.mark.parametrize(
    "metric", ["HTTPCode_Target_5XX_Count", "HTTPCode_ELB_5XX_Count", "HTTPCode_ELB_502_Count"]
)
def test_alb_5xx_inside_an_expression_is_alb_5xx_increase(
    cloudwatch: "CloudWatchClient", metric: str
) -> None:
    configuration = {
        "metrics": [
            expression_query("100 * m1 / m2"),
            metric_query("RequestCount", return_data=False),
            metric_query(metric, return_data=False),
        ]
    }

    incident = build(cloudwatch, alarm_event(configuration))

    assert incident.scenario == "alb_5xx_increase"
    assert incident.analysis.status == "pending"
    # 同じ ALB のメトリクスが複数あっても、リソースは 1 件にする。
    assert [r.resource_id for r in incident.impact.affected_resources] == [ALB_ARN]


def test_title_uses_the_alarm_name_when_the_alb_is_unknown(cloudwatch: "CloudWatchClient") -> None:
    configuration = {"metrics": [metric_query("HTTPCode_Target_5XX_Count", dimensions={})]}

    incident = build(cloudwatch, alarm_event(configuration))

    assert incident.title == f"ALB 5xx 増加 ({NAME})"
    assert incident.impact.affected_resources == []


def test_muted_alarm_is_recorded_with_a_note(cloudwatch: "CloudWatchClient") -> None:
    incident = build(cloudwatch, alarm_event(muted=True))

    assert "通知はミュート中" in incident.timeline[0].summary


@pytest.mark.parametrize(
    ("tags", "severity"),
    [
        ({"aisre:severity": "critical"}, "critical"),
        ({"aisre:severity": "low"}, "low"),
        ({}, "medium"),
        ({"aisre:severity": "urgent"}, "medium"),
    ],
)
def test_severity_comes_from_the_tag(
    cloudwatch: "CloudWatchClient", tags: dict[str, str], severity: str
) -> None:
    put_alarm(cloudwatch, tags)

    assert build(cloudwatch).severity == severity


def test_severity_is_medium_when_the_tags_cannot_be_read(
    cloudwatch: "CloudWatchClient", monkeypatch: pytest.MonkeyPatch
) -> None:
    put_alarm(cloudwatch, {"aisre:severity": "critical"})
    fail(monkeypatch, cloudwatch, "list_tags_for_resource")

    assert build(cloudwatch).severity == "medium"


def test_threshold_comes_from_the_event_when_the_settings_cannot_be_read(
    cloudwatch: "CloudWatchClient", monkeypatch: pytest.MonkeyPatch
) -> None:
    put_alarm(cloudwatch)
    fail(monkeypatch, cloudwatch, "describe_alarms")

    trigger = build(cloudwatch).trigger

    assert (trigger.threshold, trigger.comparison) == (50.0, "unknown")


def test_deleted_alarm_is_treated_as_unreadable(cloudwatch: "CloudWatchClient") -> None:
    trigger = build(cloudwatch).trigger

    assert (trigger.threshold, trigger.comparison) == (50.0, "unknown")


def test_missing_threshold_is_an_error(cloudwatch: "CloudWatchClient") -> None:
    with pytest.raises(UnsupportedAlarmError):
        build(cloudwatch, alarm_event(threshold=None))


def test_anomaly_detection_needs_no_threshold(cloudwatch: "CloudWatchClient") -> None:
    event = alarm_event(CONFIGURATIONS["anomaly_detection"], threshold=None)

    trigger = build(cloudwatch, event).trigger

    assert (trigger.threshold, trigger.comparison) == (None, "unknown")
