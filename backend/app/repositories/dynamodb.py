"""DynamoDB に保存する実装。テーブルの形は docs/06-infrastructure.md「DynamoDB」。"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError
from pydantic import TypeAdapter, ValidationError

from app.models import Incident, IncidentStatus, IncidentSummary, Ulid
from app.repositories.base import IncidentPage
from app.repositories.paging import Position

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_dynamodb.type_defs import AttributeValueTypeDef

_MAX_BODY_BYTES = 350 * 1024
_RETENTION = timedelta(days=365)
# 索引のパーティションキーは必須なので、全件を並べる索引では固定値にする。
_LIST_PK = "INCIDENT"
_ULID = TypeAdapter(Ulid)


class VersionConflictError(Exception):
    """読んだ後に、別の処理が同じ Incident を書き換えていた。"""


@dataclass(frozen=True)
class AlarmRecord:
    """アラームごとの控え。イベントの重複と、順序の入れ替わりを見分けるために使う。"""

    alarm_arn: str
    incident_id: str | None = None
    last_ok_at: datetime | None = None
    # 保存済みの version。0 は、まだ保存されていないことを表す。
    version: int = 0


class IncidentTooLargeError(ValueError):
    """body が上限を超えた。"""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _list_sk(detected_at: datetime, incident_id: str) -> str:
    """文字列の順が時刻の順になるように、小数部まで桁数をそろえる。"""
    return f"{detected_at.astimezone(UTC):%Y-%m-%dT%H:%M:%S.%fZ}#{incident_id}"


class DynamoDbIncidentRepository:
    """FastAPI は複数のスレッドから呼ぶ。そのため、boto3 の resource ではなく client を使う。

    resource はスレッドの間で共有できない。
    """

    def __init__(
        self, client: "DynamoDBClient", table_name: str, now: Callable[[], datetime] = _utc_now
    ) -> None:
        self._client = client
        self._table_name = table_name
        self._now = now

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        if status is None:
            index, key, value = "by_detected_at", "list_pk", _LIST_PK
        else:
            index, key, value = "by_status", "status", status.value
        condition = "#key = :value"
        values: dict[str, AttributeValueTypeDef] = {":value": {"S": value}}
        if next_token is not None:
            last = Position.decode(next_token, status=status)
            condition += " AND list_sk < :last"
            values[":last"] = {"S": _list_sk(last.detected_at, last.id)}
        # 1 件多く読み、続きがあるかを確かめる。
        response = self._client.query(
            TableName=self._table_name,
            IndexName=index,
            KeyConditionExpression=condition,
            # status は DynamoDB の予約語なので、別名で書く。
            ExpressionAttributeNames={"#key": key},
            ExpressionAttributeValues=values,
            ScanIndexForward=False,
            Limit=limit + 1,
        )
        found = [
            IncidentSummary.model_validate_json(item["summary"]["S"]) for item in response["Items"]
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
        response = self._client.get_item(
            TableName=self._table_name, Key={"pk": {"S": _pk(incident_id)}}, ConsistentRead=True
        )
        item = response.get("Item")
        return Incident.model_validate_json(item["body"]["S"]) if item else None

    def create_incident(self, incident: Incident) -> None:
        """同じ id がすでにあれば VersionConflictError を送出する。"""
        self._put(incident, expected_version=None)

    def update_incident(self, incident: Incident) -> Incident:
        """version には、読んだときの値を入れて渡す。1 増やして保存し、保存した内容を返す。

        保存済みの version と違えば、何も書かずに VersionConflictError を送出する。
        """
        updated = incident.model_copy(update={"version": incident.version + 1})
        self._put(updated, expected_version=incident.version)
        return updated

    def get_alarm_record(self, alarm_arn: str) -> AlarmRecord:
        raise NotImplementedError

    def save_alarm(
        self,
        record: AlarmRecord,
        *,
        create: Incident | None = None,
        update: Incident | None = None,
    ) -> None:
        raise NotImplementedError

    def _put(self, incident: Incident, *, expected_version: int | None) -> None:
        """expected_version が None なら、まだ保存されていない場合だけ書き込む。"""
        item = self._to_item(incident)
        try:
            if expected_version is None:
                self._client.put_item(
                    TableName=self._table_name,
                    Item=item,
                    ConditionExpression="attribute_not_exists(pk)",
                )
            else:
                self._client.put_item(
                    TableName=self._table_name,
                    Item=item,
                    ConditionExpression="version = :expected",
                    ExpressionAttributeValues={":expected": {"N": str(expected_version)}},
                )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise VersionConflictError(incident.id) from error
            raise

    def _to_item(self, incident: Incident) -> "dict[str, AttributeValueTypeDef]":
        body = incident.model_dump_json()
        # model_copy は検証しないため、書き込む内容をここで検証する。
        Incident.model_validate_json(body)
        size = len(body.encode())
        if size > _MAX_BODY_BYTES:
            raise IncidentTooLargeError(f"body is {size} bytes, the limit is {_MAX_BODY_BYTES}")
        return {
            "pk": {"S": _pk(incident.id)},
            "body": {"S": body},
            "summary": {"S": IncidentSummary.from_incident(incident).model_dump_json()},
            "version": {"N": str(incident.version)},
            "status": {"S": incident.status.value},
            "list_pk": {"S": _LIST_PK},
            "list_sk": {"S": _list_sk(incident.detected_at, incident.id)},
            "expires_at": {"N": str(int((self._now() + _RETENTION).timestamp()))},
        }


def _pk(incident_id: str) -> str:
    return f"INCIDENT#{incident_id}"
