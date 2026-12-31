"""ローカルの AWS Emulator にテーブルを作り、疑似 Incident を入れる (D-40)。"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient


def ensure_local(endpoint_url: str) -> None:
    raise NotImplementedError


def seed(client: "DynamoDBClient", table_name: str) -> bool:
    raise NotImplementedError
