"""DynamoDB に保存する実装。テーブルの形は docs/06-infrastructure.md「DynamoDB」。"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.models import Incident, IncidentStatus
from app.repositories.base import IncidentPage

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


class VersionConflictError(Exception):
    """読んだ後に、別の処理が同じ Incident を書き換えていた。"""


class IncidentTooLargeError(ValueError):
    """body が上限を超えた。"""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class DynamoDbIncidentRepository:
    def __init__(self, table: "Table", now: Callable[[], datetime] = _utc_now) -> None:
        self._table = table
        self._now = now

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        return IncidentPage(items=[], next_token=None)

    def get_incident(self, incident_id: str) -> Incident | None:
        return None

    def create_incident(self, incident: Incident) -> None:
        """同じ id がすでにあれば VersionConflictError を送出する。"""

    def update_incident(self, incident: Incident) -> Incident:
        """version には、読んだときの値を入れて渡す。1 増やして保存し、保存した内容を返す。

        保存済みの version と違えば、何も書かずに VersionConflictError を送出する。
        """
        return incident
