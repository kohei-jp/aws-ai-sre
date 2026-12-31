"""アラームの発火のイベントから、新しい Incident を作る。"""

from datetime import datetime

from app.ingest.alarm import AlarmReader
from app.ingest.event import AlarmEvent
from app.models import Incident


class UnsupportedAlarmError(ValueError):
    """アラームの種類かしきい値が、イベントから分からない。"""


def new_incident(event: AlarmEvent, reader: AlarmReader, now: datetime) -> Incident:
    raise NotImplementedError
