import json
import polars as pl
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from logger import log
from utils import safe_ident
from base_loader import BaseLoader


class RdlLoader(BaseLoader):
    """Загружает сырые данные в локальный RDL (полная перезапись)."""

    def __init__(self, engine: Engine, schema_name: str):
        self.engine = engine
        self.schema_name = schema_name

    def load_all(self, dataframes: dict[str, pl.DataFrame]):
        try:
            with self.engine.begin() as conn:
                conn.execute(text(
                    f"CREATE SCHEMA IF NOT EXISTS {safe_ident(self.schema_name)};"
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
        prepared_df = self._prepare_df(df)

        try:
            prepared_df.write_database(
                table_name=qualified,
                connection=conn,
                if_table_exists="replace",
            )
            log.info(f"RDL: загружено {prepared_df.height} строк в {qualified}")
        except Exception as e:
            log.error(f"RDL: ошибка при загрузке в {qualified}: {e}")
            raise

    @staticmethod
    def _prepare_df(df: pl.DataFrame) -> pl.DataFrame:
        """
        Преобразует столбцы со словарями/структурами/списками в JSON-строки,
        чтобы psycopg2 мог записать их в PostgreSQL (json/jsonb/text).
        """
        if df.is_empty():
            return df

        for col in df.columns:
            dtype = df.schema[col]
            if dtype in (pl.Struct, pl.List, pl.Object):
                df = df.with_columns(
                    pl.col(col).map_elements(
                        lambda x: (
                            json.dumps(x, ensure_ascii=False, default=str)
                            if x is not None
                            else None
                        ),
                        return_dtype=pl.String,
                    ).alias(col)
                )
        return df