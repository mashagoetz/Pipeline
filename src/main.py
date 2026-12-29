import sys
from config import TargetPostgresConfig, RemotePostgresConfig, TableConfig
from connect import get_postgres_engine
from read import RemoteTableReader
from load_rdl import RdlLoader
from load_ppl import PplLoader
from logger import log


def main():
    log.info("=== СТАРТ КОНВЕЙЕРА ===")
    try:
        target_pg = TargetPostgresConfig()
        remote_pg = RemotePostgresConfig()
        tbl = TableConfig()

        remote_rdl_schema = tbl.remote_rdl_schema or tbl.rdl_schema

        target_engine = get_postgres_engine(target_pg)
        remote_engine = get_postgres_engine(remote_pg)

        reader = RemoteTableReader(remote_engine, remote_rdl_schema)
        dataframes = reader.read_all()

        if not dataframes:
            log.warning("Нет данных для загрузки. Завершение.")
            return

        RdlLoader(target_engine, tbl.rdl_schema).load_all(dataframes)
        PplLoader(
            target_engine,
            rdl_schema=tbl.rdl_schema,
            ppl_schema=tbl.ppl_schema,
        ).load_all()

        log.info("=== КОНВЕЙЕР УСПЕШНО ЗАВЕРШЕН ===")

    except Exception as e:
        log.critical(f"Критическая ошибка: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()