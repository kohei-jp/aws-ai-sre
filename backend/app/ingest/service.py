"""アラームのイベントを取り込む。

動きは docs/06-infrastructure.md「重複と再発」に従う。
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.repositories.dynamodb import DynamoDbIncidentRepository


class Result(StrEnum):
    """処理の結果。ログに出す。"""

    EXCLUDED = "excluded"
    ALREADY_PROCESSED = "already_processed"
    CREATED = "created"
    FIRED_AGAIN = "fired_again"
    RECOVERED = "recovered"
    # OK の時刻だけを控えに残し、Incident は変えていない。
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
        raise NotImplementedError
