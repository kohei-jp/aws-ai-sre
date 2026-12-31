from app.config import Settings
from app.repositories.base import IncidentPage, IncidentRepository, InvalidNextTokenError
from app.repositories.mock import MockIncidentRepository

__all__ = ["IncidentPage", "IncidentRepository", "InvalidNextTokenError", "create_repository"]


def create_repository(settings: Settings) -> IncidentRepository:
    return MockIncidentRepository([])
