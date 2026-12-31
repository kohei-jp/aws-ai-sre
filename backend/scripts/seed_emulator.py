"""ローカルの AWS Emulator にテーブルを作り、疑似 Incident を入れる (D-40)。

`make dev-emulator` から実行する。
"""

import os
import sys
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import boto3

from app.repositories.dynamodb import DynamoDbIncidentRepository
from app.repositories.mock import load_mock_incidents
from scripts.incidents_table import create_incidents_table

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient


def ensure_local(endpoint_url: str) -> None:
    """設定を誤ったときに、実際の AWS にテーブルを作らないようにする。"""
    if urlsplit(endpoint_url).hostname not in ("127.0.0.1", "localhost"):
        sys.exit(f"接続先がローカルではないため中止しました: {endpoint_url}")


def seed(client: "DynamoDBClient", table_name: str) -> bool:
    """テーブルを作って疑似 Incident を入れる。すでにテーブルがあれば、何もせず False を返す。"""
    try:
        create_incidents_table(client, table_name)
    except client.exceptions.ResourceInUseException:
        return False
    client.get_waiter("table_exists").wait(TableName=table_name)
    repository = DynamoDbIncidentRepository(client, table_name)
    for incident in load_mock_incidents():
        repository.create_incident(incident)
    return True


def main() -> None:
    client = boto3.client("dynamodb", region_name=os.environ["AWS_REGION"])
    ensure_local(client.meta.endpoint_url)
    created = seed(client, os.environ["AISRE_INCIDENTS_TABLE_NAME"])
    print("疑似 Incident を入れました。" if created else "テーブルがあるため、そのまま使います。")


if __name__ == "__main__":
    main()
