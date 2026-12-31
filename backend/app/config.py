"""環境変数 (AISRE_*) から読む設定。"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env には後の Step の変数も書けるように、未知の変数を無視する。
    model_config = SettingsConfigDict(env_prefix="AISRE_", env_file=".env", extra="ignore")

    data_source: Literal["mock", "dynamodb"] = "mock"
    # data_source が dynamodb のとき必須。
    incidents_table_name: str | None = None
    # カンマ区切り。list 型にすると、環境変数に JSON で書く必要がある。
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]
