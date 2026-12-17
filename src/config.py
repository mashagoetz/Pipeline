from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

class TargetPostgresConfig(BaseSettings):
    host: str
    port: int
    user: str
    password: str
    dbname: str

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="TARGET_PG_",
        extra="ignore"
    )

class RemotePostgresConfig(BaseSettings):
    host: str
    port: int
    user: str
    password: str
    dbname: str

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="REMOTE_PG_",
        extra="ignore"
    )

class TableConfig(BaseSettings):
    rdl_schema: str
    ppl_schema: str
    remote_rdl_schema: str

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore"
    )