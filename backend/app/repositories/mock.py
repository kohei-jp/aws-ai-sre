from collections.abc import Iterable

from app.models import Incident, IncidentStatus
from app.repositories.base import IncidentPage


def load_mock_incidents() -> list[Incident]:
    return []


class MockIncidentRepository:
    def __init__(self, incidents: Iterable[Incident]) -> None:
        pass

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        return IncidentPage(items=[], next_token=None)

    def get_incident(self, incident_id: str) -> Incident | None:
        return None
