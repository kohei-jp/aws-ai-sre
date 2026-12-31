"""アラームのイベントの例。AWS のドキュメントにある例を元にしている。"""

import json
from typing import Any

from tests.factories import ACCOUNT_ID, ALB_NAME, REGION

FIRED_AT = "2026-12-13T01:08:00.989+0000"


def metric_query(
    name: str,
    *,
    namespace: str = "AWS/ApplicationELB",
    dimensions: dict[str, str] | None = None,
    return_data: bool = True,
) -> dict[str, Any]:
    if dimensions is None:
        dimensions = {"LoadBalancer": ALB_NAME}
    return {
        "id": "m1",
        "metricStat": {
            "metric": {"dimensions": dimensions, "name": name, "namespace": namespace},
            "period": 60,
            "stat": "Sum",
        },
        "returnData": return_data,
    }


def expression_query(expression: str) -> dict[str, Any]:
    return {"id": "e1", "expression": expression, "label": "label", "returnData": True}


CONFIGURATIONS: dict[str, dict[str, Any]] = {
    "metric": {"metrics": [metric_query("HTTPCode_Target_5XX_Count")]},
    "metric_math": {
        "metrics": [
            expression_query("100 * m1 / m2"),
            metric_query("HTTPCode_ELB_5XX_Count", return_data=False),
            metric_query("RequestCount", return_data=False),
        ]
    },
    "anomaly_detection": {
        "metrics": [
            metric_query("HTTPCode_Target_5XX_Count"),
            expression_query("ANOMALY_DETECTION_BAND(m1, 2)"),
        ]
    },
    "composite": {
        "alarmRule": "ALARM(a) OR ALARM(b)",
        "actionsSuppressor": "maintenance",
        "actionsSuppressorWaitPeriod": 120,
    },
    "log": {
        "logGroupIdentifiers": ["/ecs/shop-api"],
        "queryString": "fields @message | filter @message like /ERROR/",
        "aggregationExpression": "count(*)",
        "threshold": 10.0,
        "comparisonOperator": "GreaterThanThreshold",
    },
}


def alarm_event(
    configuration: dict[str, Any] | None = None,
    *,
    name: str = "shop-prod-alb-5xx",
    threshold: float | None = 50.0,
    muted: bool = False,
    value: str = "ALARM",
    at: str = FIRED_AT,
) -> dict[str, Any]:
    state: dict[str, Any] = {
        "value": value,
        "reason": "Threshold Crossed",
        "timestamp": at,
    }
    if threshold is not None:
        state["reasonData"] = json.dumps({"version": "1.0", "threshold": threshold})
    detail: dict[str, Any] = {
        "alarmName": name,
        "configuration": configuration or CONFIGURATIONS["metric"],
        "previousState": {"value": "OK", "reason": "ok", "timestamp": FIRED_AT},
        "state": state,
    }
    if muted:
        detail["muteDetail"] = {"mutedByArn": "arn", "muteWindowStart": FIRED_AT}
    return {
        "version": "0",
        "id": "c4c1c1c9-6542-e61b-6ef0-8c4d36933a92",
        "detail-type": "CloudWatch Alarm State Change",
        "source": "aws.cloudwatch",
        "account": ACCOUNT_ID,
        "time": "2026-12-13T01:08:01Z",
        "region": REGION,
        "resources": [f"arn:aws:cloudwatch:{REGION}:{ACCOUNT_ID}:alarm:{name}"],
        "detail": detail,
    }
