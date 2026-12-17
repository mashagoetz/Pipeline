import re
import polars as pl
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from logger import log

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _safe_ident(name: str) -> str:
    if not _IDENT_RE.match(name):
        raise ValueError(f"Недопустимое имя идентификатора: {name!r}")
    return f'"{name}"'


class RdlLoader:
    """Загружает сырые данные в локальный RDL (полная перезапись)."""

    def __init__(self, engine: Engine, schema_name: str):
        self.engine = engine
        self.schema_name = schema_name

    def load_all(self, dataframes: dict[str, pl.DataFrame]):
        try:
            with self.engine.begin() as conn:
                conn.execute(text(
                    f"CREATE SCHEMA IF NOT EXISTS {_safe_ident(self.schema_name)};"
                ))
                for table_name, df in dataframes.items():
                    self._load_table(conn, table_name, df)
            log.info("RDL: все таблицы загружены (один commit).")
        except SQLAlchemyError as e:
            log.error(f"RDL: ошибка транзакции: {e}")
            raise

    def _load_table(self, conn, table_name: str, df: pl.DataFrame):
        if df.is_empty():
            log.warning(f"RDL: таблица {table_name} пуста, пропуск.")
            return

        qualified = f"{self.schema_name}.{table_name}"

        try:
            df.write_database(
                table_name=qualified,
                connection=conn,
                if_table_exists="replace",
            )
            log.info(f"RDL: загружено {df.height} строк в {qualified}")
        except Exception as e:
            log.error(f"RDL: ошибка при загрузке в {qualified}: {e}")
            raise