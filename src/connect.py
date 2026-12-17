from sqlalchemy import create_engine, Engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from logger import log


class ConnectionManager:
    @staticmethod
    def get_postgres_engine(config) -> Engine:
        url = URL.create(
            drivername="postgresql+psycopg2",
            username=config.user,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.dbname,
            query={"client_encoding": "UTF8"}
        )
        log.info(
            f"Создание подключения к Postgres {config.host}:{config.port}/{config.dbname}"
        )
        try:
            engine = create_engine(url, pool_pre_ping=True)
            # Проверяем, что подключение реально работает
            with engine.connect():
                pass
            return engine
        except SQLAlchemyError as e:
            log.error(
                f"Не удалось подключиться к Postgres {config.host}:{config.port}: {e}"
            )
            raise