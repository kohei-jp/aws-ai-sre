from app.config import Settings
from app.repositories.base import IncidentPage, IncidentRepository, InvalidNextTokenError
from app.repositories.mock import MockIncidentRepository, load_mock_incidents

__all__ = ["IncidentPage", "IncidentRepository", "InvalidNextTokenError", "create_repository"]


def create_repository(settings: Settings) -> IncidentRepository:
    if settings.data_source == "mock":
        return MockIncidentRepository(load_mock_incidents())
    # DynamoDB の実装は Step 2 で追加する。モックに切り替えて動かすと、誤りに気付けない。
    raise NotImplementedError(f"data source is not implemented yet: {settings.data_source}")
