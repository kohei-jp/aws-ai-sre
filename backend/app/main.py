from typing import Any

from fastapi import FastAPI

from app.config import Settings
from app.repositories import IncidentRepository, create_repository


def create_app(settings: Settings, repository: IncidentRepository) -> FastAPI:
    return FastAPI()


_settings = Settings()
app = create_app(_settings, create_repository(_settings))


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return {}
