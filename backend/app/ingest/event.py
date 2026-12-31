"""EventBridge から届く、アラームの状態変化のイベント。

形は AWS のドキュメントに従う。
https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/cloudwatch-and-eventbridge.html
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.models import UtcDatetime


class _EventModel(BaseModel):
    # AWS が項目を足しても取り込めるように、未知のフィールドを無視する。
    model_config = ConfigDict(extra="ignore", alias_generator=to_camel)


class Metric(_EventModel):
    namespace: str
    name: str
    dimensions: dict[str, str] = {}


class MetricStat(_EventModel):
    metric: Metric


class MetricQuery(_EventModel):
    expression: str | None = None
    metric_stat: MetricStat | None = None
    return_data: bool = False


class Configuration(_EventModel):
    """アラームの種類によって、入っている項目が違う。"""

    metrics: list[MetricQuery] = []
    alarm_rule: str | None = None
    query_string: str | None = None
    aggregation_expression: str | None = None
    # 次の 2 つがあるのは、ログのアラームだけである。
    threshold: float | None = None
    comparison_operator: str | None = None


class State(_EventModel):
    value: Literal["ALARM", "OK"]
    reason: str
    # JSON 文字列。種類によっては入っていない。
    reason_data: str | None = None
    timestamp: UtcDatetime


class Detail(_EventModel):
    alarm_name: str
    state: State
    configuration: Configuration
    # ミュート中のときだけ入っている。
    mute_detail: dict[str, object] | None = None


class AlarmEvent(_EventModel):
    id: str
    account: str
    region: str
    resources: list[str] = Field(min_length=1)
    detail: Detail

    @property
    def alarm_arn(self) -> str:
        return self.resources[0]
