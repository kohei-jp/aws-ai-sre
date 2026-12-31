"""環境変数 (AISRE_*) から読む設定。"""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env には後の Step の変数も書けるように、未知の変数を無視する。
    model_config = SettingsConfigDict(env_prefix="AISRE_", env_file=".env", extra="ignore")

    data_source: Literal["mock", "dynamodb"] = "mock"
