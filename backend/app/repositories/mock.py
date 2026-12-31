"""JSON のモックデータを返す、Step 1 用の実装。"""

import base64
from collections.abc import Iterable
from pathlib import Path

from pydantic import BaseModel, ConfigDict, TypeAdapter

from app.models import Incident, IncidentStatus, IncidentSummary, Ulid, UtcDatetime
from app.repositories.base import IncidentPage, InvalidNextTokenError

_DATA_PATH = Path(__file__).parent.parent / "data" / "mock_incidents.json"


def load_mock_incidents() -> list[Incident]:
    return TypeAdapter(list[Incident]).validate_json(_DATA_PATH.read_bytes())


class _Position(BaseModel):
    """next_token の中身。前のページの最後の Incident の位置を表す。

    件数で表すと、途中で新しい Incident が増えたときに重複や漏れが出る。
    """

    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus | None
    detected_at: UtcDatetime
    id: Ulid

    def encode(self) -> str:
        return base64.urlsafe_b64encode(self.model_dump_json().encode()).decode()

    @classmethod
    def decode(cls, token: str) -> "_Position":
        try:
            return cls.model_validate_json(base64.b64decode(token, altchars=b"-_", validate=True))
        except ValueError as error:
            raise InvalidNextTokenError("next_token is not readable") from error


class MockIncidentRepository:
    def __init__(self, incidents: Iterable[Incident]) -> None:
        self._incidents = sorted(incidents, key=lambda i: (i.detected_at, i.id), reverse=True)

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        found = [i for i in self._incidents if status is None or i.status == status]
        if next_token is not None:
            last = _Position.decode(next_token)
            if last.status != status:
                raise InvalidNextTokenError("next_token was issued for another status")
            found = [i for i in found if (i.detected_at, i.id) < (last.detected_at, last.id)]
        page = found[:limit]
        position = None
        if len(found) > limit:
            position = _Position(status=status, detected_at=page[-1].detected_at, id=page[-1].id)
        return IncidentPage(
            items=[IncidentSummary.from_incident(i) for i in page],
            next_token=position.encode() if position else None,
        )

    def get_incident(self, incident_id: str) -> Incident | None:
        return next((i for i in self._incidents if i.id == incident_id), None)
