"""docs/04-api.md の並び順とページング、docs/02-architecture.md の切り替えを確かめる。"""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.models import Incident, IncidentStatus, IncidentSummary
from app.repositories import IncidentRepository, InvalidNextTokenError, create_repository
from app.repositories.mock import MockIncidentRepository
from tests.factories import incident_data


def make_incident(suffix: str, detected_at: str, status: str = "open") -> Incident:
    """id の末尾 4 文字と検知時刻 (2026-12-13 の UTC) だけが違う Incident。"""
    data = incident_data()
    data |= {
        "id": f"01JF3Q8Z5N6V7W8X9Y0ZAB{suffix}",
        "display_id": f"INC-20261213-{suffix}",
        "detected_at": f"2026-12-13T{detected_at}:00Z",
        "status": status,
    }
    return Incident.model_validate(data)


INCIDENTS = [
    make_incident("AAA1", "01:00"),
    make_incident("AAA3", "03:00", "resolved"),
    make_incident("AAA4", "02:00"),
    make_incident("AAA5", "02:00"),
    make_incident("AAA2", "04:00"),
]
NEWEST_FIRST = ["AAA2", "AAA3", "AAA5", "AAA4", "AAA1"]


@pytest.fixture
def repository() -> IncidentRepository:
    return MockIncidentRepository(INCIDENTS)


def suffixes(items: list[IncidentSummary]) -> list[str]:
    return [item.id[-4:] for item in items]


def test_newest_first_and_same_time_by_id_descending(repository: IncidentRepository) -> None:
    page = repository.list_incidents()
    assert suffixes(page.items) == NEWEST_FIRST
    assert page.next_token is None


def test_filter_by_status(repository: IncidentRepository) -> None:
    page = repository.list_incidents(status=IncidentStatus.RESOLVED)
    assert suffixes(page.items) == ["AAA3"]


def test_no_match_returns_an_empty_page(repository: IncidentRepository) -> None:
    assert repository.list_incidents().items
    page = repository.list_incidents(status=IncidentStatus.MITIGATED)
    assert page.items == []
    assert page.next_token is None


@pytest.mark.parametrize("limit", [1, 2, 5])
def test_following_tokens_returns_everything_once(
    repository: IncidentRepository, limit: int
) -> None:
    page = repository.list_incidents(limit=limit)
    found = suffixes(page.items)
    while page.next_token is not None:
        assert len(page.items) == limit
        page = repository.list_incidents(limit=limit, next_token=page.next_token)
        found += suffixes(page.items)
    assert found == NEWEST_FIRST


def test_paging_with_status(repository: IncidentRepository) -> None:
    first = repository.list_incidents(status=IncidentStatus.OPEN, limit=2)
    assert first.next_token is not None
    second = repository.list_incidents(
        status=IncidentStatus.OPEN, limit=2, next_token=first.next_token
    )
    assert suffixes(first.items + second.items) == ["AAA2", "AAA5", "AAA4", "AAA1"]
    assert second.next_token is None


def test_new_incident_between_pages_causes_no_duplicate_or_gap(
    repository: IncidentRepository,
) -> None:
    first = repository.list_incidents(limit=2)
    grown = MockIncidentRepository([*INCIDENTS, make_incident("AAA6", "05:00")])
    rest = grown.list_incidents(next_token=first.next_token)
    assert suffixes(first.items + rest.items) == NEWEST_FIRST


@pytest.mark.parametrize("token", ["", "x", "日本語", "e30=", "bm90IGpzb24=", "gICA"])
def test_unreadable_token_is_rejected(repository: IncidentRepository, token: str) -> None:
    with pytest.raises(InvalidNextTokenError):
        repository.list_incidents(next_token=token)


@pytest.mark.parametrize("status", [None, IncidentStatus.RESOLVED])
def test_token_with_another_status_is_rejected(
    repository: IncidentRepository, status: IncidentStatus | None
) -> None:
    token = repository.list_incidents(status=IncidentStatus.OPEN, limit=1).next_token
    assert token is not None
    with pytest.raises(InvalidNextTokenError):
        repository.list_incidents(status=status, next_token=token)


def test_get_incident(repository: IncidentRepository) -> None:
    assert repository.get_incident(INCIDENTS[0].id) == INCIDENTS[0]
    assert repository.get_incident("01JF3Q8Z5N6V7W8X9Y0ZABZZZZ") is None


def test_mock_data_source_serves_the_mock_data(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AISRE_DATA_SOURCE", "mock")
    assert len(create_repository(Settings()).list_incidents().items) == 4


def test_dynamodb_data_source_does_not_fall_back_to_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    """DynamoDB の実装は Step 2 で作る。それまでは起動時に失敗させる。"""
    monkeypatch.setenv("AISRE_DATA_SOURCE", "dynamodb")
    with pytest.raises(NotImplementedError, match="dynamodb"):
        create_repository(Settings())


def test_unknown_data_source_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AISRE_DATA_SOURCE", "unknown")
    with pytest.raises(ValidationError, match="data_source"):
        Settings()
