import polars as pl
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from logger import log
from utils import safe_ident


class RemoteTableReader:
    """Читает все таблицы из указанной схемы удалённой БД (через SSH-туннель)."""

    def __init__(self, engine: Engine, schema_name: str):
        self.engine = engine
        self.schema_name = schema_name

    def list_tables(self) -> list[str]:
        try:
            insp = inspect(self.engine)
            tables = insp.get_table_names(schema=self.schema_name)
            log.info(f"Найдено таблиц в {self.schema_name}: {len(tables)} -> {tables}")
            if not tables:
                log.warning(f"Схема {self.schema_name} пуста или не содержит таблиц.")
            return tables
        except SQLAlchemyError as e:
            log.error(f"Не удалось получить список таблиц схемы {self.schema_name}: {e}")
            raise

    def read_all(self, tables: list[str] | None = None) -> dict[str, pl.DataFrame]:
        """Возвращает {имя_таблицы: DataFrame}."""
        if tables is None:
            tables = self.list_tables()

        dataframes: dict[str, pl.DataFrame] = {}
        for table in tables:
            log.info(f"Чтение таблицы {self.schema_name}.{table} ...")
            try:
                query = text(
                    f"SELECT * FROM {safe_ident(self.schema_name)}.{safe_ident(table)}"
                )
                with self.engine.connect() as conn:
                    df = pl.read_database(
                        query=query,
                        connection=conn,
                        infer_schema_length=None,
                    )
                dataframes[table] = df
                log.info(f"Прочитано {df.height} строк из {self.schema_name}.{table}")
            except SQLAlchemyError as e:
                log.error(f"SQL-ошибка при чтении {self.schema_name}.{table}: {e}")
                raise
            except Exception as e:
                log.error(f"Ошибка при чтении {self.schema_name}.{table}: {e}")
                raise
        return dataframes