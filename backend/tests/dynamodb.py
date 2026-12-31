"""テスト用の DynamoDB テーブル。"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import boto3
from moto import mock_aws

from app.models import Incident
from app.repositories.dynamodb import DynamoDbIncidentRepository
from scripts.incidents_table import create_incidents_table
from tests.factories import REGION

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

TABLE_NAME = "incidents-test"


@contextmanager
def incidents_table() -> Iterator["Table"]:
    with mock_aws():
        create_incidents_table(boto3.client("dynamodb", region_name=REGION), TABLE_NAME)
        yield boto3.resource("dynamodb", region_name=REGION).Table(TABLE_NAME)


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
