"""docs/06-infrastructure.md の受け入れ条件「重複と再発」と、取込の除外を確かめる。"""

import logging
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import boto3
import pytest

from app.ingest import handler as handler_module
from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.ingest.service import AlarmIngester, Result
from app.models import Incident, IncidentStatus
from app.repositories.dynamodb import DynamoDbIncidentRepository, VersionConflictError
from tests.alarm_events import alarm_event
from tests.dynamodb import TABLE_NAME, incidents_table, make_repository
from tests.factories import REGION

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


def at(time: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-13T{time}+00:00")


def event(value: str, time: str, **options: Any) -> AlarmEvent:
    raw = alarm_event(value=value, at=f"2026-12-13T{time}.000+0000", **options)
    return AlarmEvent.model_validate(raw)


@pytest.fixture
def table() -> Iterator["Table"]:
    with incidents_table() as table:
        yield table


@pytest.fixture
def repository(table: "Table") -> DynamoDbIncidentRepository:
    return make_repository(table, lambda: NOW)


@pytest.fixture
def ingester(repository: DynamoDbIncidentRepository) -> AlarmIngester:
    reader = AlarmReader(boto3.client("cloudwatch", region_name=REGION))
    return AlarmIngester(repository, reader, lambda: NOW)


def incidents(repository: DynamoDbIncidentRepository) -> list[Incident]:
    """新しい順に返す。"""
    found = [repository.get_incident(item.id) for item in repository.list_incidents().items]
    return [incident for incident in found if incident is not None]


def only(repository: DynamoDbIncidentRepository) -> Incident:
    [incident] = incidents(repository)
    return incident


def timeline(incident: Incident) -> list[tuple[str, datetime]]:
    return [(item.kind.value, item.at) for item in incident.timeline]


def set_status(repository: DynamoDbIncidentRepository, status: IncidentStatus) -> None:
    repository.update_incident(only(repository).model_copy(update={"status": status}))


# 新しい Incident にする条件


def test_first_alarm_creates_an_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    assert ingester.ingest(event("ALARM", "01:00:00")).result == Result.CREATED

    assert only(repository).detected_at == at("01:00:00")


@pytest.mark.parametrize("status", [IncidentStatus.MITIGATED, IncidentStatus.RESOLVED])
def test_alarm_after_a_person_closed_the_incident_creates_a_new_one(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository, status: IncidentStatus
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    set_status(repository, status)

    assert ingester.ingest(event("ALARM", "01:10:00")).result == Result.CREATED

    new, old = incidents(repository)
    assert (new.status, new.trigger.fired_count) == ("open", 1)
    assert (old.status, old.trigger.fired_count) == (status, 1)


def test_alarm_before_the_recovery_is_added_to_the_open_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))

    assert ingester.ingest(event("ALARM", "05:00:00")).result == Result.FIRED_AGAIN

    incident = only(repository)
    assert incident.version == 2
    assert incident.updated_at == NOW
    assert incident.trigger.fired_count == 2
    assert incident.trigger.state_changed_at == at("01:00:00")
    assert incident.trigger.last_fired_at == at("05:00:00")
    assert timeline(incident) == [
        ("alarm_triggered", at("01:00:00")),
        ("alarm_triggered", at("05:00:00")),
    ]


def test_alarm_exactly_60_minutes_after_the_recovery_is_added(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    ingester.ingest(event("OK", "01:10:00"))

    assert ingester.ingest(event("ALARM", "02:10:00")).result == Result.FIRED_AGAIN

    incident = only(repository)
    assert incident.trigger.fired_count == 2
    assert incident.trigger.recovered_at is None


def test_alarm_more_than_60_minutes_after_the_recovery_creates_a_new_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    ingester.ingest(event("OK", "01:10:00"))

    assert ingester.ingest(event("ALARM", "02:10:01")).result == Result.CREATED

    new, old = incidents(repository)
    assert (new.trigger.fired_count, new.trigger.recovered_at) == (1, None)
    assert (old.trigger.fired_count, old.trigger.recovered_at) == (1, at("01:10:00"))


def test_alarm_creates_a_new_incident_when_the_last_one_has_expired(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository, table: "Table"
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    table.delete_item(Key={"pk": f"INCIDENT#{only(repository).id}"})

    assert ingester.ingest(event("ALARM", "01:10:00")).result == Result.CREATED


def test_alarms_are_told_apart_by_the_arn(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00", name="a"))
    ingester.ingest(event("ALARM", "01:00:00", name="b"))

    assert len(incidents(repository)) == 2


# 復旧


@pytest.mark.parametrize("status", list(IncidentStatus))
def test_recovery_is_recorded_without_changing_the_status(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository, status: IncidentStatus
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    set_status(repository, status)

    assert ingester.ingest(event("OK", "01:10:00")).result == Result.RECOVERED

    incident = only(repository)
    assert incident.status == status
    assert incident.trigger.recovered_at == at("01:10:00")
    assert timeline(incident)[-1] == ("alarm_recovered", at("01:10:00"))


def test_second_recovery_does_not_change_the_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    ingester.ingest(event("OK", "01:10:00"))
    before = only(repository)

    assert ingester.ingest(event("OK", "01:20:00")).result == Result.OK_RECORDED

    assert only(repository) == before


def test_ok_without_an_incident_creates_nothing(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    assert ingester.ingest(event("OK", "01:00:00")).result == Result.OK_RECORDED

    assert incidents(repository) == []


# 重複と順序の入れ替わり


def test_processing_every_event_twice_gives_the_same_result(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    for item in [
        event("ALARM", "01:00:00"),
        event("OK", "01:10:00"),
        event("ALARM", "01:20:00"),
        event("OK", "01:30:00"),
    ]:
        ingester.ingest(item)
        before = only(repository)

        assert ingester.ingest(item).result == Result.ALREADY_PROCESSED

        assert only(repository) == before


def test_ok_that_arrives_before_its_alarm_is_recorded_on_the_new_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("OK", "01:10:00"))
    ingester.ingest(event("ALARM", "01:00:00"))

    incident = only(repository)
    assert incident.trigger.recovered_at == at("01:10:00")
    assert timeline(incident) == [
        ("alarm_triggered", at("01:00:00")),
        ("alarm_recovered", at("01:10:00")),
    ]


def test_ok_that_arrives_before_the_recurrence_keeps_the_recovery(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    ingester.ingest(event("OK", "01:30:00"))
    ingester.ingest(event("ALARM", "01:20:00"))

    incident = only(repository)
    assert incident.trigger.fired_count == 2
    assert incident.trigger.recovered_at == at("01:30:00")
    assert timeline(incident) == [
        ("alarm_triggered", at("01:00:00")),
        ("alarm_triggered", at("01:20:00")),
        ("alarm_recovered", at("01:30:00")),
    ]


def test_ok_older_than_the_last_alarm_does_not_recover_the_incident(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    ingester.ingest(event("ALARM", "01:20:00"))
    ingester.ingest(event("OK", "01:10:00"))

    incident = only(repository)
    assert incident.trigger.recovered_at is None
    assert timeline(incident) == [
        ("alarm_triggered", at("01:00:00")),
        ("alarm_recovered", at("01:10:00")),
        ("alarm_triggered", at("01:20:00")),
    ]


def test_ok_older_than_the_incident_does_not_change_it(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    before = only(repository)

    ingester.ingest(event("OK", "00:50:00"))

    assert only(repository) == before


# 同時の処理


def interrupt(
    monkeypatch: pytest.MonkeyPatch,
    repository: DynamoDbIncidentRepository,
    action: Callable[[], object],
    times: int = 1,
) -> None:
    """控えを読んだ直後に、別の処理が書き込んだ状態を作る。"""
    original = repository.get_alarm_record
    remaining = [action] * times

    def read(alarm_arn: str) -> Any:
        record = original(alarm_arn)
        if remaining:
            remaining.pop()()
        return record

    monkeypatch.setattr(repository, "get_alarm_record", read)


def test_two_alarms_at_the_same_time_make_one_incident(
    ingester: AlarmIngester,
    repository: DynamoDbIncidentRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    interrupt(monkeypatch, repository, lambda: ingester.ingest(event("ALARM", "01:00:00")))

    ingester.ingest(event("ALARM", "01:00:30"))

    assert only(repository).trigger.fired_count == 2


def test_change_by_a_person_at_the_same_time_is_kept(
    ingester: AlarmIngester,
    repository: DynamoDbIncidentRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    original = repository.get_incident
    changed = False

    def read(incident_id: str) -> Incident | None:
        nonlocal changed
        incident = original(incident_id)
        if not changed and incident is not None:
            changed = True
            repository.update_incident(
                incident.model_copy(update={"status": IncidentStatus.MITIGATED})
            )
        return incident

    monkeypatch.setattr(repository, "get_incident", read)

    ingester.ingest(event("OK", "01:10:00"))

    incident = only(repository)
    assert incident.status == "mitigated"
    assert incident.trigger.recovered_at == at("01:10:00")


@pytest.mark.parametrize(("conflicts", "succeeds"), [(3, True), (4, False)])
def test_conflicts_are_retried_up_to_3_times(
    ingester: AlarmIngester,
    repository: DynamoDbIncidentRepository,
    monkeypatch: pytest.MonkeyPatch,
    conflicts: int,
    succeeds: bool,
) -> None:
    def touch_record() -> None:
        # 控えだけを書き換えて、読んだ version を古くする。
        repository.save_alarm(original(event("OK", "01:00:00").alarm_arn))

    original = repository.get_alarm_record
    interrupt(monkeypatch, repository, touch_record, conflicts)

    if succeeds:
        assert ingester.ingest(event("ALARM", "01:00:00")).result == Result.CREATED
    else:
        with pytest.raises(VersionConflictError):
            ingester.ingest(event("ALARM", "01:00:00"))
        assert incidents(repository) == []


# timeline の上限


def test_full_timeline_gets_no_alarm_events_but_the_count_goes_up(
    ingester: AlarmIngester, repository: DynamoDbIncidentRepository
) -> None:
    ingester.ingest(event("ALARM", "01:00:00"))
    incident = only(repository)
    repository.update_incident(incident.model_copy(update={"timeline": incident.timeline * 199}))

    ingester.ingest(event("ALARM", "01:10:00"))
    assert len(only(repository).timeline) == 200
    ingester.ingest(event("OK", "01:20:00"))
    ingester.ingest(event("ALARM", "01:30:00"))

    incident = only(repository)
    assert len(incident.timeline) == 200
    assert incident.trigger.fired_count == 3
    assert incident.trigger.last_fired_at == at("01:30:00")


# 控えの保存


def test_alarm_record_expires_365_days_after_the_last_write(
    ingester: AlarmIngester, table: "Table"
) -> None:
    alarm = event("ALARM", "01:00:00")
    ingester.ingest(alarm)

    item = table.get_item(Key={"pk": f"ALARM#{alarm.alarm_arn}"})["Item"]

    assert item["expires_at"] == int(datetime(2027, 12, 13, 12, 0, tzinfo=UTC).timestamp())


# Lambda の入り口


@pytest.fixture
def lambda_handler(
    table: "Table", monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[dict[str, Any], object], None]]:
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.setenv("AISRE_INCIDENTS_TABLE_NAME", TABLE_NAME)
    # 前のテストの接続先を使わないようにする。
    handler_module.create_ingester.cache_clear()
    yield handler_module.handler


@pytest.mark.parametrize("name", ["TargetTracking-service/shop", "aisre-system-api-5xx"])
def test_excluded_alarms_create_nothing(
    lambda_handler: Callable[[dict[str, Any], object], None],
    repository: DynamoDbIncidentRepository,
    name: str,
) -> None:
    lambda_handler(alarm_event(name=name), None)

    assert incidents(repository) == []


def test_handler_records_the_incident_and_logs_the_result(
    lambda_handler: Callable[[dict[str, Any], object], None],
    repository: DynamoDbIncidentRepository,
    caplog: pytest.LogCaptureFixture,
) -> None:
    raw = alarm_event()
    with caplog.at_level(logging.INFO, logger="app.ingest"):
        lambda_handler(raw, None)

    [record] = [r for r in caplog.records if r.name == "app.ingest.handler"]
    logged = {key: record.__dict__.get(key) for key in ("event_id", "alarm_name", "result")}
    assert logged == {
        "event_id": raw["id"],
        "alarm_name": "shop-prod-alb-5xx",
        "result": "created",
    }
    assert record.__dict__["incident_id"] == only(repository).id
