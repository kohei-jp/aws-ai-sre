"""取込の Lambda の入り口。EventBridge から呼ばれる。

失敗したら例外のまま終える。Lambda が再試行し、だめならイベントが IngestDlq に残る。
"""

import logging
import os
from datetime import UTC, datetime
from functools import cache

import boto3
from botocore.config import Config

from app.config import Settings
from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.ingest.service import AlarmIngester
from app.repositories.dynamodb import DynamoDbIncidentRepository

logger = logging.getLogger(__name__)

# 既定の 60 秒のままだと、応答を待つうちに Lambda のタイムアウト (30 秒) になる。
_CLIENT_CONFIG = Config(connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 2})


@cache
def create_ingester() -> AlarmIngester:
    """接続を使い回すため、Lambda の実行環境ごとに 1 回だけ作る。"""
    table_name = Settings().incidents_table_name
    if not table_name:
        raise ValueError("AISRE_INCIDENTS_TABLE_NAME is required")
    region = os.environ.get("AWS_REGION")
    dynamodb = boto3.client("dynamodb", region_name=region, config=_CLIENT_CONFIG)
    cloudwatch = boto3.client("cloudwatch", region_name=region, config=_CLIENT_CONFIG)
    return AlarmIngester(
        DynamoDbIncidentRepository(dynamodb, table_name),
        AlarmReader(cloudwatch),
        lambda: datetime.now(UTC),
    )


def handler(event: dict[str, object], context: object) -> None:
    alarm = AlarmEvent.model_validate(event)
    outcome = create_ingester().ingest(alarm)
    # extra の項目は、Lambda の JSON 形式のログにそのまま載る。
    logger.info(
        "ingested an alarm event",
        extra={
            "event_id": alarm.id,
            "alarm_name": alarm.detail.alarm_name,
            "incident_id": outcome.incident_id,
            "result": outcome.result.value,
        },
    )
