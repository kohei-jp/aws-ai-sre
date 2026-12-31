import os

import boto3

from app.config import Settings
from app.repositories.base import IncidentPage, IncidentRepository, InvalidNextTokenError
from app.repositories.dynamodb import DynamoDbIncidentRepository
from app.repositories.mock import MockIncidentRepository, load_mock_incidents

__all__ = ["IncidentPage", "IncidentRepository", "InvalidNextTokenError", "create_repository"]


def create_repository(settings: Settings) -> IncidentRepository:
    if settings.data_source == "mock":
        return MockIncidentRepository(load_mock_incidents())
    if not settings.incidents_table_name:
        raise ValueError("AISRE_INCIDENTS_TABLE_NAME is required when the data source is dynamodb")
    # boto3 は AWS_REGION を読まない。未設定なら None になり、プロファイルのリージョンを使う。
    dynamodb = boto3.resource("dynamodb", region_name=os.environ.get("AWS_REGION"))
    return DynamoDbIncidentRepository(dynamodb.Table(settings.incidents_table_name))
