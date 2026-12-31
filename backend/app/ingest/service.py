"""アラームのイベントを取り込む。

動きは docs/06-infrastructure.md「重複と再発」に従う。
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.ingest.incident import new_incident, recovered_event, triggered_event
from app.models import AlarmTrigger, Incident, IncidentStatus, TimelineEvent
from app.repositories.dynamodb import (
    AlarmRecord,
    DynamoDbIncidentRepository,
    VersionConflictError,
)

# Auto Scaling が自動で作るアラームと、本システム自身のアラーム。
_EXCLUDED_PREFIXES = ("TargetTracking-", "aisre-system-")
_RECURRENCE_PERIOD = timedelta(minutes=60)
_MAX_TIMELINE = 200
_MAX_RETRIES = 3


class Result(StrEnum):
    """処理の結果。ログに出す。"""

    EXCLUDED = "excluded"
    ALREADY_PROCESSED = "already_processed"
    CREATED = "created"
    FIRED_AGAIN = "fired_again"
    RECOVERED = "recovered"
    # OK の時刻を控えに残した。Incident は復旧にしていない。
    OK_RECORDED = "ok_recorded"


@dataclass(frozen=True)
class Outcome:
    result: Result
    incident_id: str | None = None


class AlarmIngester:
    def __init__(
        self,
        repository: DynamoDbIncidentRepository,
        reader: AlarmReader,
        now: Callable[[], datetime],
    ) -> None:
        self._repository = repository
        self._reader = reader
        self._now = now

    def ingest(self, event: AlarmEvent) -> Outcome:
        if event.detail.alarm_name.startswith(_EXCLUDED_PREFIXES):
            return Outcome(Result.EXCLUDED)
        for _ in range(_MAX_RETRIES):
            try:
                return self._ingest_once(event)
            except VersionConflictError:
                # 同時に別の処理が書いていた。読み直してやり直す。
                continue
        return self._ingest_once(event)

    def _ingest_once(self, event: AlarmEvent) -> Outcome:
        record = self._repository.get_alarm_record(event.alarm_arn)
        incident = self._repository.get_incident(record.incident_id) if record.incident_id else None
        if event.detail.state.value == "ALARM":
            return self._fire(event, record, incident)
        return self._recover(event, record, incident)

    def _fire(self, event: AlarmEvent, record: AlarmRecord, incident: Incident | None) -> Outcome:
        fired_at = event.detail.state.timestamp
        if incident is not None and fired_at <= incident.trigger.last_fired_at:
            return Outcome(Result.ALREADY_PROCESSED, incident.id)
        # この発火より新しい OK が、先に届いていることがある。
        last_ok_at = record.last_ok_at
        recovered_at = last_ok_at if last_ok_at and last_ok_at > fired_at else None

        if incident is None or _is_new_failure(incident, fired_at):
            created = new_incident(event, self._reader, self._now())
            if recovered_at is not None:
                created = self._change(
                    created,
                    recovered_event(event.detail.alarm_name, recovered_at),
                    recovered_at=recovered_at,
                )
            self._repository.save_alarm(replace(record, incident_id=created.id), create=created)
            return Outcome(Result.CREATED, created.id)

        updated = self._change(
            incident,
            triggered_event(event),
            fired_count=incident.trigger.fired_count + 1,
            last_fired_at=fired_at,
            recovered_at=recovered_at,
        )
        self._repository.save_alarm(record, update=updated)
        return Outcome(Result.FIRED_AGAIN, incident.id)

    def _recover(
        self, event: AlarmEvent, record: AlarmRecord, incident: Incident | None
    ) -> Outcome:
        ok_at = event.detail.state.timestamp
        if record.last_ok_at is not None and ok_at <= record.last_ok_at:
            return Outcome(Result.ALREADY_PROCESSED, record.incident_id)
        new_record = replace(record, last_ok_at=ok_at)

        if (
            incident is None
            or incident.trigger.recovered_at is not None
            or ok_at < incident.trigger.state_changed_at
        ):
            self._repository.save_alarm(new_record)
            return Outcome(Result.OK_RECORDED, record.incident_id)

        recovery = recovered_event(event.detail.alarm_name, ok_at)
        if ok_at < incident.trigger.last_fired_at:
            # その後にまた発火しているので、出来事としてだけ残す。
            self._repository.save_alarm(new_record, update=self._change(incident, recovery))
            return Outcome(Result.OK_RECORDED, incident.id)
        updated = self._change(incident, recovery, recovered_at=ok_at)
        self._repository.save_alarm(new_record, update=updated)
        return Outcome(Result.RECOVERED, incident.id)

    def _change(self, incident: Incident, item: TimelineEvent, **trigger: object) -> Incident:
        """trigger の項目を変え、timeline に出来事を足す。検証は、保存するときに行う。"""
        timeline = incident.timeline
        if len(timeline) < _MAX_TIMELINE:
            timeline = sorted([*timeline, item], key=lambda event: event.at)
        new_trigger: AlarmTrigger = incident.trigger.model_copy(update=trigger)
        return incident.model_copy(
            update={"trigger": new_trigger, "timeline": timeline, "updated_at": self._now()}
        )


def _is_new_failure(incident: Incident, fired_at: datetime) -> bool:
    if incident.status != IncidentStatus.OPEN:
        return True
    recovered_at = incident.trigger.recovered_at
    return recovered_at is not None and fired_at - recovered_at > _RECURRENCE_PERIOD
