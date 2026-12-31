"""一覧のページングで、実装の間で共有する部品。"""

import base64

from pydantic import BaseModel, ConfigDict

from app.models import IncidentStatus, Ulid, UtcDatetime
from app.repositories.base import InvalidNextTokenError


class Position(BaseModel):
    """next_token の中身。前のページの最後の Incident の位置を表す。

    件数で表すと、途中で新しい Incident が増えたときに重複や漏れが出る。
    """

    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus | None
    detected_at: UtcDatetime
    id: Ulid

    def encode(self) -> str:
        return base64.urlsafe_b64encode(self.model_dump_json().encode()).decode()

    @classmethod
    def decode(cls, token: str, *, status: IncidentStatus | None) -> "Position":
        """status には、今回の絞り込みを渡す。取得時と違えば InvalidNextTokenError になる。"""
        try:
            position = cls.model_validate_json(
                base64.b64decode(token, altchars=b"-_", validate=True)
            )
        # 9999 年末や 1 年の始めの時刻は、UTC に直すと datetime の範囲を超える。
        except (ValueError, OverflowError) as error:
            raise InvalidNextTokenError("next_token is not readable") from error
        if position.status != status:
            raise InvalidNextTokenError("next_token was issued for another status")
        return position
