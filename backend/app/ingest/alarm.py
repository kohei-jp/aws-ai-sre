"""イベントに含まれないアラームの情報を、CloudWatch から読む。"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.models import Severity

if TYPE_CHECKING:
    from mypy_boto3_cloudwatch import CloudWatchClient


@dataclass(frozen=True)
class AlarmSettings:
    threshold: float | None
    comparison: str | None


class AlarmReader:
    def __init__(self, client: "CloudWatchClient") -> None:
        self._client = client

    def get_severity(self, alarm_arn: str) -> Severity:
        raise NotImplementedError

    def get_settings(self, alarm_name: str) -> AlarmSettings | None:
        raise NotImplementedError
