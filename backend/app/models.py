"""Incident data model. The specification is docs/03-data-model.md."""

from typing import Self

from pydantic import BaseModel


class Incident(BaseModel):
    pass


class IncidentSummary(BaseModel):
    @classmethod
    def from_incident(cls, incident: Incident) -> Self:
        return cls()
