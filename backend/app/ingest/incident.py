"""アラームの発火のイベントから、新しい Incident を作る。

値の決め方は docs/06-infrastructure.md「アラームの取込」に従う。
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from ulid import ULID

from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent, Configuration, Metric
from app.models import (
    JST,
    Actor,
    AlarmTrigger,
    AlarmType,
    Analysis,
    AnalysisStatus,
    Analyzer,
    AwsResource,
    Feedback,
    Impact,
    Incident,
    IncidentStatus,
    InvestigationWindow,
    Scenario,
    TimelineEvent,
    TimelineKind,
)

_ALB_NAMESPACE = "AWS/ApplicationELB"
_INVESTIGATION_PERIOD = timedelta(minutes=60)
# 設定を読めなかったことを表す。画面では「取得できませんでした」と表示する。
_UNKNOWN_COMPARISON = "unknown"


class UnsupportedAlarmError(ValueError):
    """アラームの種類かしきい値が、イベントから分からない。"""


@dataclass(frozen=True)
class _Target:
    """アラームが見ているもの。"""

    alarm_type: AlarmType
    expression: str | None = None
    metric: Metric | None = None


def new_incident(event: AlarmEvent, reader: AlarmReader, now: datetime) -> Incident:
    detail = event.detail
    fired_at = detail.state.timestamp
    metrics = [q.metric_stat.metric for q in detail.configuration.metrics if q.metric_stat]
    alb_5xx = [metric for metric in metrics if _is_alb_5xx(metric)]
    incident_id = str(ULID.from_datetime(now))
    return Incident(
        id=incident_id,
        display_id=f"INC-{fired_at.astimezone(JST):%Y%m%d}-{incident_id[-4:]}",
        schema_version=1,
        version=1,
        title=_title(detail.alarm_name, alb_5xx),
        status=IncidentStatus.OPEN,
        severity=reader.get_severity(event.alarm_arn),
        scenario=Scenario.ALB_5XX_INCREASE if alb_5xx else Scenario.OTHER,
        account_id=event.account,
        region=event.region,
        dedup_key=event.alarm_arn,
        trigger=_trigger(event, reader),
        impact=Impact(
            summary=f"アラーム {detail.alarm_name} が発火しました。影響の範囲は未調査です。",
            affected_resources=_albs(event, metrics),
            started_at=fired_at,
        ),
        investigation_window=InvestigationWindow(start=fired_at - _INVESTIGATION_PERIOD),
        timeline=[triggered_event(event)],
        evidence=[],
        analysis=Analysis(
            status=AnalysisStatus.PENDING if alb_5xx else AnalysisStatus.NOT_SUPPORTED,
            analyzer=Analyzer.BEDROCK,
            cause_candidates=[],
            recommended_actions=[],
            open_questions=[],
        ),
        feedback=Feedback(cause_verdicts=[]),
        detected_at=fired_at,
        created_at=now,
        updated_at=now,
    )


def triggered_event(event: AlarmEvent) -> TimelineEvent:
    note = " (通知はミュート中)" if event.detail.mute_detail else ""
    return TimelineEvent(
        at=event.detail.state.timestamp,
        kind=TimelineKind.ALARM_TRIGGERED,
        summary=f"アラーム {event.detail.alarm_name} が ALARM になった{note}",
        actor=Actor.SYSTEM,
        evidence_ids=[],
    )


def recovered_event(alarm_name: str, at: datetime) -> TimelineEvent:
    return TimelineEvent(
        at=at,
        kind=TimelineKind.ALARM_RECOVERED,
        summary=f"アラーム {alarm_name} が OK に戻った",
        actor=Actor.SYSTEM,
        evidence_ids=[],
    )


def _is_alb_5xx(metric: Metric) -> bool:
    return metric.namespace == _ALB_NAMESPACE and (
        metric.name == "HTTPCode_Target_5XX_Count" or metric.name.startswith("HTTPCode_ELB_5")
    )


def _alb_id(metric: Metric) -> str | None:
    """ディメンションの値は `app/<ALB 名>/<ID>` の形をしている。"""
    if metric.namespace != _ALB_NAMESPACE:
        return None
    value = metric.dimensions.get("LoadBalancer", "")
    return value if value.count("/") == 2 else None


def _title(alarm_name: str, alb_5xx: list[Metric]) -> str:
    if not alb_5xx:
        return alarm_name
    alb_id = next(filter(None, map(_alb_id, alb_5xx)), None)
    return f"ALB 5xx 増加 ({alb_id.split('/')[1] if alb_id else alarm_name})"


def _albs(event: AlarmEvent, metrics: list[Metric]) -> list[AwsResource]:
    # 中国などのリージョンでは、ARN の先頭 (パーティション) が違う。
    partition = event.alarm_arn.split(":")[1]
    prefix = f"arn:{partition}:elasticloadbalancing:{event.region}:{event.account}"
    # 順序を保って重複を除く。
    alb_ids = dict.fromkeys(filter(None, map(_alb_id, metrics)))
    return [
        AwsResource(
            resource_type="AWS::ElasticLoadBalancingV2::LoadBalancer",
            resource_id=f"{prefix}:loadbalancer/{alb_id}",
            name=alb_id.split("/")[1],
            account_id=event.account,
            region=event.region,
        )
        for alb_id in alb_ids
    ]


def _target(configuration: Configuration) -> _Target:
    """上の条件ほど優先する。順序は設計書の表に合わせる。"""
    if configuration.alarm_rule is not None:
        return _Target(AlarmType.COMPOSITE, configuration.alarm_rule)
    if configuration.query_string is not None:
        parts = (configuration.query_string, configuration.aggregation_expression)
        return _Target(AlarmType.LOG, "\n".join(part for part in parts if part))
    for query in configuration.metrics:
        if query.expression and "ANOMALY_DETECTION_BAND" in query.expression:
            return _Target(AlarmType.ANOMALY_DETECTION, query.expression)
    returned = [query for query in configuration.metrics if query.return_data]
    for query in returned:
        if query.expression:
            return _Target(AlarmType.METRIC_MATH, query.expression)
    for query in returned:
        if query.metric_stat:
            return _Target(AlarmType.METRIC, metric=query.metric_stat.metric)
    raise UnsupportedAlarmError("the alarm type cannot be determined from the configuration")


def _trigger(event: AlarmEvent, reader: AlarmReader) -> AlarmTrigger:
    detail = event.detail
    target = _target(detail.configuration)
    threshold, comparison = _condition(event, target.alarm_type, reader)
    return AlarmTrigger(
        alarm_name=detail.alarm_name,
        alarm_arn=event.alarm_arn,
        alarm_type=target.alarm_type,
        namespace=target.metric.namespace if target.metric else None,
        metric_name=target.metric.name if target.metric else None,
        expression=target.expression,
        threshold=threshold,
        comparison=comparison,
        state_changed_at=detail.state.timestamp,
        reason=detail.state.reason,
        fired_count=1,
        last_fired_at=detail.state.timestamp,
    )


def _condition(
    event: AlarmEvent, alarm_type: AlarmType, reader: AlarmReader
) -> tuple[float | None, str | None]:
    """しきい値と比較方法。値を持たない種類では None にする (D-22)。"""
    if alarm_type == AlarmType.COMPOSITE:
        return None, None
    if alarm_type == AlarmType.LOG:
        configuration = event.detail.configuration
        threshold, comparison = configuration.threshold, configuration.comparison_operator
    else:
        settings = reader.get_settings(event.detail.alarm_name)
        threshold = settings.threshold if settings else None
        comparison = settings.comparison if settings else None
    comparison = comparison or _UNKNOWN_COMPARISON
    if alarm_type == AlarmType.ANOMALY_DETECTION:
        return None, comparison
    if threshold is None:
        threshold = _threshold_of_reason(event.detail.state.reason_data)
    return threshold, comparison


def _threshold_of_reason(reason_data: str | None) -> float:
    try:
        return float(json.loads(reason_data or "")["threshold"])
    except (KeyError, TypeError, ValueError) as error:
        raise UnsupportedAlarmError("the threshold cannot be read from the event") from error
