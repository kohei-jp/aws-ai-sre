"""API のルート。仕様は docs/04-api.md。"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum
from pydantic import BaseModel, ConfigDict

from app.config import Settings
from app.errors import ApiError, ErrorCode, ErrorResponse, install_error_handlers
from app.models import Incident, IncidentStatus
from app.repositories import (
    IncidentPage,
    IncidentRepository,
    InvalidNextTokenError,
    create_repository,
)


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    data_source: str


def _get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _get_repository(request: Request) -> IncidentRepository:
    repository: IncidentRepository = request.app.state.repository
    return repository


Repository = Annotated[IncidentRepository, Depends(_get_repository)]

# default を指定すると、FastAPI 標準の 422 の型 (HTTPValidationError) が OpenAPI に載らない。
_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    "default": {"model": ErrorResponse, "description": "Error"}
}

router = APIRouter(responses=_ERROR_RESPONSES)


@router.get("/health")
def get_health(settings: Annotated[Settings, Depends(_get_settings)]) -> Health:
    return Health(status="ok", data_source=settings.data_source)


@router.get("/api/v1/incidents")
def list_incidents(
    repository: Repository,
    status: IncidentStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    next_token: str | None = None,
) -> IncidentPage:
    try:
        return repository.list_incidents(status=status, limit=limit, next_token=next_token)
    except InvalidNextTokenError as error:
        raise ApiError(422, ErrorCode.INVALID_REQUEST, str(error)) from error


@router.get("/api/v1/incidents/{incident_id}")
def get_incident(repository: Repository, incident_id: str) -> Incident:
    incident = repository.get_incident(incident_id)
    if incident is None:
        raise ApiError(404, ErrorCode.INCIDENT_NOT_FOUND, "Incident not found.")
    return incident


def create_app(settings: Settings, repository: IncidentRepository) -> FastAPI:
    # 末尾の / を転送すると、存在しないパスが 404 にならない。
    app = FastAPI(title="AWS AI SRE API", version="1", redirect_slashes=False)
    app.state.settings = settings
    app.state.repository = repository
    app.include_router(router)
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET"]
    )
    return app


_settings = Settings()
app = create_app(_settings, create_repository(_settings))

# AWS Lambda の入口 (API Gateway HTTP API から呼ばれる)。
handler = Mangum(app, lifespan="off")
