"""テスト用の DynamoDB テーブル。形は docs/06-infrastructure.md「DynamoDB」に合わせる。"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import boto3
from moto import mock_aws

from app.models import Incident
from app.repositories.dynamodb import DynamoDbIncidentRepository
from tests.factories import REGION

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

TABLE_NAME = "incidents-test"


@contextmanager
def incidents_table() -> Iterator["Table"]:
    with mock_aws():
        yield boto3.resource("dynamodb", region_name=REGION).create_table(
            TableName=TABLE_NAME,
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": name, "AttributeType": "S"}
                for name in ("pk", "list_pk", "status", "list_sk")
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": index,
                    "KeySchema": [
                        {"AttributeName": key, "KeyType": "HASH"},
                        {"AttributeName": "list_sk", "KeyType": "RANGE"},
                    ],
                    "Projection": {
                        "ProjectionType": "INCLUDE",
                        "NonKeyAttributes": ["summary"],
                    },
                }
                for index, key in [("by_detected_at", "list_pk"), ("by_status", "status")]
            ],
        )


def make_repository(
    table: "Table", now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> DynamoDbIncidentRepository:
    client = boto3.client("dynamodb", region_name=REGION)
    return DynamoDbIncidentRepository(client, table.name, now)


def fill(table: "Table", incidents: Iterable[Incident]) -> DynamoDbIncidentRepository:
    repository = make_repository(table)
    for incident in incidents:
        repository.create_incident(incident)
    return repository
