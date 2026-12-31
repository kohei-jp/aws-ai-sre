"""docs/06-infrastructure.md「ローカルでの動作確認」の受け入れ条件。"""

import boto3
import pytest
from moto import mock_aws

from app.repositories.dynamodb import DynamoDbIncidentRepository
from app.repositories.mock import load_mock_incidents
from scripts.seed_emulator import ensure_local, main, seed
from tests.dynamodb import TABLE_NAME, incidents_table, make_repository
from tests.factories import REGION


def test_seed_creates_the_table_with_every_mock_incident() -> None:
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)

        assert seed(client, TABLE_NAME) is True

        repository = DynamoDbIncidentRepository(client, TABLE_NAME)
        for incident in load_mock_incidents():
            assert repository.get_incident(incident.id) == incident


def test_seed_keeps_the_data_when_the_table_exists() -> None:
    with incidents_table() as table:
        incident = load_mock_incidents()[0]
        make_repository(table).create_incident(incident)
        before = table.scan()["Items"]

        assert seed(boto3.client("dynamodb", region_name=REGION), TABLE_NAME) is False

        assert table.scan()["Items"] == before


@pytest.mark.parametrize("url", ["https://127.0.0.1:9297", "https://localhost:9297"])
def test_local_endpoint_is_accepted(url: str) -> None:
    ensure_local(url)


@pytest.mark.parametrize(
    "url",
    [
        "https://dynamodb.ap-northeast-1.amazonaws.com",
        "https://127.0.0.1.example.com",
        "https://localhost@example.com",
    ],
)
def test_other_endpoints_are_rejected(url: str) -> None:
    with pytest.raises(SystemExit):
        ensure_local(url)


def test_main_creates_no_table_when_the_endpoint_is_aws(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.setenv("AISRE_INCIDENTS_TABLE_NAME", TABLE_NAME)
    with mock_aws():
        with pytest.raises(SystemExit):
            main()

        assert boto3.client("dynamodb", region_name=REGION).list_tables()["TableNames"] == []
