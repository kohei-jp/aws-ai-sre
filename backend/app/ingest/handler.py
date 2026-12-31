"""取込の Lambda の入り口。EventBridge から呼ばれる。"""

from functools import cache

from app.ingest.service import AlarmIngester


@cache
def create_ingester() -> AlarmIngester:
    raise NotImplementedError


def handler(event: dict[str, object], context: object) -> None:
    raise NotImplementedError
