"""DynamoDB に保存する実装。テーブルの形は docs/06-infrastructure.md「DynamoDB」。"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.conditions import Attr, ConditionBase, Key
from botocore.exceptions import ClientError
from pydantic import TypeAdapter, ValidationError

from app.models import Incident, IncidentStatus, IncidentSummary, Ulid
from app.repositories.base import IncidentPage
from app.repositories.paging import Position

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

_MAX_BODY_BYTES = 350 * 1024
_RETENTION = timedelta(days=365)
# 索引のパーティションキーは必須なので、全件を並べる索引では固定値にする。
_LIST_PK = "INCIDENT"
_ULID = TypeAdapter(Ulid)


class VersionConflictError(Exception):
    """読んだ後に、別の処理が同じ Incident を書き換えていた。"""


class IncidentTooLargeError(ValueError):
    """body が上限を超えた。"""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _list_sk(detected_at: datetime, incident_id: str) -> str:
    """文字列の順が時刻の順になるように、小数部まで桁数をそろえる。"""
    return f"{detected_at.astimezone(UTC):%Y-%m-%dT%H:%M:%S.%fZ}#{incident_id}"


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
        condition: ConditionBase
        if status is None:
            index, condition = "by_detected_at", Key("list_pk").eq(_LIST_PK)
        else:
            index, condition = "by_status", Key("status").eq(status.value)
        if next_token is not None:
            last = Position.decode(next_token, status=status)
            condition &= Key("list_sk").lt(_list_sk(last.detected_at, last.id))
        # 1 件多く読み、続きがあるかを確かめる。
        response = self._table.query(
            IndexName=index,
            KeyConditionExpression=condition,
            ScanIndexForward=False,
            Limit=limit + 1,
        )
        found = [
            IncidentSummary.model_validate_json(str(item["summary"])) for item in response["Items"]
        ]
        items = found[:limit]
        # 1 回に読める量 (1MB) を超えると、件数が足りなくても続きが残る。
        has_more = len(found) > limit or "LastEvaluatedKey" in response
        position = None
        if has_more and items:
            position = Position(status=status, detected_at=items[-1].detected_at, id=items[-1].id)
        return IncidentPage(items=items, next_token=position.encode() if position else None)

    def get_incident(self, incident_id: str) -> Incident | None:
        # 長すぎるキーは DynamoDB がエラーにするため、先に形式を確かめる。
        try:
            _ULID.validate_python(incident_id)
        except ValidationError:
            return None
        # 更新の直後に読んでも、古い version を返さないようにする。
        response = self._table.get_item(Key={"pk": _pk(incident_id)}, ConsistentRead=True)
        item = response.get("Item")
        return Incident.model_validate_json(str(item["body"])) if item else None

    def create_incident(self, incident: Incident) -> None:
        """同じ id がすでにあれば VersionConflictError を送出する。"""
        self._put(incident, Attr("pk").not_exists())

    def update_incident(self, incident: Incident) -> Incident:
        """version には、読んだときの値を入れて渡す。1 増やして保存し、保存した内容を返す。

        保存済みの version と違えば、何も書かずに VersionConflictError を送出する。
        """
        updated = incident.model_copy(update={"version": incident.version + 1})
        self._put(updated, Attr("version").eq(incident.version))
        return updated

    def _put(self, incident: Incident, condition: ConditionBase) -> None:
        try:
            self._table.put_item(Item=self._to_item(incident), ConditionExpression=condition)
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise VersionConflictError(incident.id) from error
            raise

    def _to_item(self, incident: Incident) -> dict[str, Any]:
        body = incident.model_dump_json()
        # model_copy は検証しないため、書き込む内容をここで検証する。
        Incident.model_validate_json(body)
        size = len(body.encode())
        if size > _MAX_BODY_BYTES:
            raise IncidentTooLargeError(f"body is {size} bytes, the limit is {_MAX_BODY_BYTES}")
        return {
            "pk": _pk(incident.id),
            "body": body,
            "summary": IncidentSummary.from_incident(incident).model_dump_json(),
            "version": incident.version,
            "status": incident.status.value,
            "list_pk": _LIST_PK,
            "list_sk": _list_sk(incident.detected_at, incident.id),
            "expires_at": int((self._now() + _RETENTION).timestamp()),
        }


def _pk(incident_id: str) -> str:
    return f"INCIDENT#{incident_id}"
