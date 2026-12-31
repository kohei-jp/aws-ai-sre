"""Incident の取得方法を差し替えるためのインターフェース (D-6)。"""

from typing import Protocol

from pydantic import BaseModel, ConfigDict

from app.models import Incident, IncidentStatus, IncidentSummary


class InvalidNextTokenError(ValueError):
    """next_token を読み取れないか、取得時と違う status で使われた。"""


class IncidentPage(BaseModel):
    """一覧の 1 ページ。続きの有無は next_token だけで判断する。"""

    model_config = ConfigDict(extra="forbid")

    items: list[IncidentSummary]
    next_token: str | None


class IncidentRepository(Protocol):
    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        limit: int = 20,
        next_token: str | None = None,
    ) -> IncidentPage:
        """detected_at の新しい順に返す。同じ時刻なら id の降順にする。

        next_token が不正なら InvalidNextTokenError を送出する。
        """
        ...

    def get_incident(self, incident_id: str) -> Incident | None: ...
