"""JSON のモックデータを返す、Step 1 用の実装。"""

from collections.abc import Iterable
from pathlib import Path

from pydantic import TypeAdapter

from app.models import Incident, IncidentStatus, IncidentSummary
from app.repositories.base import IncidentPage
from app.repositories.paging import Position

_DATA_PATH = Path(__file__).parent.parent / "data" / "mock_incidents.json"


def load_mock_incidents() -> list[Incident]:
    return TypeAdapter(list[Incident]).validate_json(_DATA_PATH.read_bytes())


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
            last = Position.decode(next_token, status=status)
            found = [i for i in found if (i.detected_at, i.id) < (last.detected_at, last.id)]
        page = found[:limit]
        position = None
        if len(found) > limit:
            position = Position(status=status, detected_at=page[-1].detected_at, id=page[-1].id)
        return IncidentPage(
            items=[IncidentSummary.from_incident(i) for i in page],
            next_token=position.encode() if position else None,
        )

    def get_incident(self, incident_id: str) -> Incident | None:
        return next((i for i in self._incidents if i.id == incident_id), None)
