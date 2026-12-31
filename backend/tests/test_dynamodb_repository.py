"""docs/06-infrastructure.md の受け入れ条件「保存」を確かめる。

一覧と詳細の条件は、モックと同じテスト (test_repository.py、test_api.py) で確かめる。
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest

from app.models import Incident, IncidentStatus, IncidentSummary
from app.repositories.dynamodb import (
    DynamoDbIncidentRepository,
    IncidentTooLargeError,
    VersionConflictError,
)
from tests.dynamodb import incidents_table, make_repository
from tests.factories import incident_data

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

NOW = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
BODY_LIMIT = 350 * 1024


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def table() -> Iterator["Table"]:
    with incidents_table() as table:
        yield table


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def repository(table: "Table", clock: Clock) -> DynamoDbIncidentRepository:
    return make_repository(table, clock)


@pytest.fixture
def incident() -> Incident:
    return Incident.model_validate(incident_data())


def stored(table: "Table", incident: Incident) -> dict[str, Any]:
    item = table.get_item(Key={"pk": f"INCIDENT#{incident.id}"}).get("Item")
    assert item is not None
    return item


def with_open_question(incident: Incident, text: str) -> Incident:
    analysis = incident.analysis.model_copy(update={"open_questions": [text]})
    return incident.model_copy(update={"analysis": analysis})


def test_stored_item_has_the_shape_in_the_design(
    table: "Table", repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    item = stored(table, incident)
    assert Incident.model_validate_json(item.pop("body")) == incident
    assert IncidentSummary.model_validate_json(item.pop("summary")) == (
        IncidentSummary.from_incident(incident)
    )
    assert item == {
        "pk": f"INCIDENT#{incident.id}",
        "version": incident.version,
        "status": "open",
        "list_pk": "INCIDENT",
        "list_sk": f"2026-12-13T01:08:00.000000Z#{incident.id}",
        "expires_at": int((NOW + timedelta(days=365)).timestamp()),
    }


def test_order_is_kept_when_only_some_times_have_a_fraction(
    repository: DynamoDbIncidentRepository,
) -> None:
    times = ["2026-12-13T01:00:00Z", "2026-12-13T01:00:00.5Z", "2026-12-13T01:00:01Z"]
    for number, detected_at in enumerate(times):
        data = incident_data()
        data |= {
            "id": f"01JF3Q8Z5N6V7W8X9Y0ZABAAA{9 - number}",
            "display_id": f"INC-20261213-AAA{9 - number}",
            "detected_at": detected_at,
        }
        repository.create_incident(Incident.model_validate(data))
    found = [item.id[-1] for item in repository.list_incidents().items]
    assert found == ["7", "8", "9"]


def test_page_cut_by_the_read_size_limit_has_a_next_token(
    repository: DynamoDbIncidentRepository,
) -> None:
    """DynamoDB は 1 回に 1MB までしか返さない。件数が limit に届かなくても、続きを示す。"""
    for number in range(8):
        data = incident_data()
        data |= {
            "id": f"01JF3Q8Z5N6V7W8X9Y0ZABAAA{number}",
            "display_id": f"INC-20261213-AAA{number}",
            "title": "a" * 150 * 1024,
        }
        repository.create_incident(Incident.model_validate(data))
    page = repository.list_incidents()
    assert 0 < len(page.items) < 8
    found = [item.id[-1] for item in page.items]
    while page.next_token is not None:
        page = repository.list_incidents(next_token=page.next_token)
        found += [item.id[-1] for item in page.items]
    assert found == list("76543210")


def test_creating_the_same_id_twice_keeps_the_first(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    with pytest.raises(VersionConflictError):
        repository.create_incident(incident.model_copy(update={"title": "second"}))
    assert repository.get_incident(incident.id) == incident


def test_update_increments_the_version_and_moves_between_status_lists(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    updated = repository.update_incident(
        incident.model_copy(update={"status": IncidentStatus.MITIGATED})
    )
    assert updated.version == incident.version + 1
    assert repository.get_incident(incident.id) == updated
    assert repository.list_incidents(status=IncidentStatus.OPEN).items == []
    assert repository.list_incidents(status=IncidentStatus.MITIGATED).items == [
        IncidentSummary.from_incident(updated)
    ]


def test_update_with_an_old_version_changes_nothing(
    table: "Table", repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    repository.update_incident(incident.model_copy(update={"title": "first"}))
    before = stored(table, incident)
    with pytest.raises(VersionConflictError):
        repository.update_incident(incident.model_copy(update={"title": "second"}))
    assert stored(table, incident) == before


def test_update_of_a_missing_incident_creates_nothing(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    with pytest.raises(VersionConflictError):
        repository.update_incident(incident)
    assert repository.get_incident(incident.id) is None


def test_every_write_extends_the_expiry_to_365_days(
    table: "Table", repository: DynamoDbIncidentRepository, clock: Clock, incident: Incident
) -> None:
    repository.create_incident(incident)
    clock.now = NOW + timedelta(days=10)
    repository.update_incident(incident)
    assert stored(table, incident)["expires_at"] == int((NOW + timedelta(days=375)).timestamp())


def test_body_at_the_limit_is_saved_and_one_byte_more_is_an_error(
    table: "Table", repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    """上限は文字数ではなくバイト数で数える。日本語は 1 文字が 3 バイトになる。"""
    base = len(with_open_question(incident, "").model_dump_json().encode())
    room = BODY_LIMIT - base
    text = "あ" * (room // 3) + "a" * (room % 3)
    with pytest.raises(IncidentTooLargeError):
        repository.create_incident(with_open_question(incident, text + "a"))
    assert repository.get_incident(incident.id) is None
    repository.create_incident(with_open_question(incident, text))
    assert len(stored(table, incident)["body"].encode()) == BODY_LIMIT


def test_update_over_the_limit_changes_nothing(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    with pytest.raises(IncidentTooLargeError):
        repository.update_incident(with_open_question(incident, "a" * BODY_LIMIT))
    assert repository.get_incident(incident.id) == incident


def test_invalid_incident_is_not_saved(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    """model_copy は検証しないため、書き込むときに確かめる。"""
    with pytest.raises(ValueError, match="display_id must be"):
        repository.create_incident(incident.model_copy(update={"display_id": "INC-1"}))
    assert repository.get_incident(incident.id) is None


def test_id_longer_than_a_dynamodb_key_is_not_found(
    repository: DynamoDbIncidentRepository, incident: Incident
) -> None:
    repository.create_incident(incident)
    assert repository.get_incident(incident.id) == incident
    assert repository.get_incident("A" * 3000) is None
