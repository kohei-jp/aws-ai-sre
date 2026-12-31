"""IncidentsTable の定義。形は docs/06-infrastructure.md「DynamoDB」に合わせる。

テストとローカルの動作確認で使う。AWS のテーブルは SAM テンプレートで作る。
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_dynamodb import DynamoDBClient


def create_incidents_table(client: "DynamoDBClient", table_name: str) -> None:
    client.create_table(
        TableName=table_name,
        BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": name, "AttributeType": "S"}
            for name in ("pk", "list_pk", "status", "list_sk")
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": index,
                "KeySchema": [
                    {"AttributeName": key, "KeyType": "HASH"},
                    {"AttributeName": "list_sk", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "INCLUDE", "NonKeyAttributes": ["summary"]},
            }
            for index, key in [("by_detected_at", "list_pk"), ("by_status", "status")]
        ],
    )
