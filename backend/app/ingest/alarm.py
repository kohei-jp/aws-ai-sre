"""イベントに含まれないアラームの情報を、CloudWatch から読む。

読めなくても取込は続ける。Incident を記録できないことの方が、困るためである。
"""

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from botocore.exceptions import BotoCoreError, ClientError

from app.models import Severity

if TYPE_CHECKING:
    from mypy_boto3_cloudwatch import CloudWatchClient

_SEVERITY_TAG = "aisre:severity"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AlarmSettings:
    threshold: float | None
    comparison: str | None


class AlarmReader:
    def __init__(self, client: "CloudWatchClient") -> None:
        self._client = client

    def get_severity(self, alarm_arn: str) -> Severity:
        """タグがない場合、値が定義外の場合、読み取りに失敗した場合は medium にする (D-30)。"""
        try:
            response = self._client.list_tags_for_resource(ResourceARN=alarm_arn)
        except (BotoCoreError, ClientError):
            logger.warning("failed to read the tags of %s", alarm_arn, exc_info=True)
            return Severity.MEDIUM
        tags = {tag["Key"]: tag["Value"] for tag in response["Tags"]}
        value = tags.get(_SEVERITY_TAG)
        if value is None:
            return Severity.MEDIUM
        try:
            return Severity(value)
        except ValueError:
            logger.warning("unknown severity %r on %s", value, alarm_arn)
            return Severity.MEDIUM

    def get_settings(self, alarm_name: str) -> AlarmSettings | None:
        """読み取りに失敗した場合と、アラームが消されていた場合は None を返す。"""
        try:
            response = self._client.describe_alarms(
                AlarmNames=[alarm_name], AlarmTypes=["MetricAlarm"]
            )
        except (BotoCoreError, ClientError):
            logger.warning("failed to read the settings of %s", alarm_name, exc_info=True)
            return None
        if not response["MetricAlarms"]:
            logger.warning("alarm %s was not found", alarm_name)
            return None
        alarm = response["MetricAlarms"][0]
        return AlarmSettings(alarm.get("Threshold"), alarm.get("ComparisonOperator"))
