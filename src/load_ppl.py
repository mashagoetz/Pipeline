from datetime import date, timedelta
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from logger import log
from utils import safe_ident
from base_loader import BaseLoader

CALENDAR_START = date(2026, 5, 1)
CALENDAR_END = date(2026, 12, 31)


class CalendarBuilder:
    """Строит и загружает таблицу календаря в PPL-схему."""

    def __init__(self, ppl_schema: str, start: date = CALENDAR_START, end: date = CALENDAR_END):
        self.ppl_schema = ppl_schema
        self.start = start
        self.end = end

    def build(self, conn):
        ppl = safe_ident(self.ppl_schema)
        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS {ppl}.calendar (
                date date PRIMARY KEY,
                is_weekend boolean NOT NULL,
                is_workday boolean NOT NULL
            );
        """))
        conn.execute(text(f"TRUNCATE TABLE {ppl}.calendar;"))

        current = self.start
        rows = []
        while current <= self.end:
            is_weekend = current.weekday() >= 5
            rows.append({"d": current, "w": is_weekend, "wd": not is_weekend})
            current += timedelta(days=1)

        conn.execute(
            text(
                f"INSERT INTO {ppl}.calendar (date, is_weekend, is_workday) "
                f"VALUES (:d, :w, :wd);"
            ),
            rows,
        )
        log.info(f"PPL: календарь загружен ({len(rows)} дней).")


# Явные DDL для каждой PPL-таблицы (с PK сразу при создании)
_TABLE_DDL = {
    "campaigns": """
        CREATE TABLE {ppl}.{staging} (
            id                  bigint PRIMARY KEY,
            name                text,
            state               text,
            status              text,
            daily_budget_amount numeric(12,2),
            daily_budget_mode   text,
            bidding_strategy    jsonb,
            time_targeting      jsonb
        );
    """,
    "negative_keywords": """
        CREATE TABLE {ppl}.{staging} (
            campaign_id bigint,
            keyword     text,
            PRIMARY KEY (campaign_id, keyword)
        );
    """,
    "ad_groups": """
        CREATE TABLE {ppl}.{staging} (
            id          bigint PRIMARY KEY,
            campaign_id bigint,
            name        text,
            status      text
        );
    """,
    "ads": """
        CREATE TABLE {ppl}.{staging} (
            id          bigint PRIMARY KEY,
            campaign_id bigint,
            ad_group_id bigint,
            type        text,
            status      text,
            title       text,
            title2      text,
            text        text,
            href        text
        );
    """,
    "keywords": """
        CREATE TABLE {ppl}.{staging} (
            id                bigint PRIMARY KEY,
            ad_group_id       bigint,
            keyword           text,
            state             text,
            bid               numeric(12,2),
            context_bid       numeric(12,2),
            strategy_priority text,
            serving_status    text,
            is_autotargeting  boolean
        );
    """,
    "keyword_bids_history": """
        CREATE TABLE {ppl}.{staging} (
            snapshot_date date,
            keyword_id    bigint,
            ad_group_id   bigint,
            campaign_id   bigint,
            search_bid    numeric(12,2),
            network_bid   numeric(12,2),
            bid_100       numeric(12,2),
            price_100     numeric(12,2),
            bid_85        numeric(12,2),
            price_85      numeric(12,2),
            bid_75        numeric(12,2),
            price_75      numeric(12,2),
            bid_65        numeric(12,2),
            price_65      numeric(12,2),
            bid_5         numeric(12,2),
            price_5       numeric(12,2),
            PRIMARY KEY (snapshot_date, keyword_id)
        );
    """,
    "bid_modifiers": """
        CREATE TABLE {ppl}.{staging} (
            id             bigint PRIMARY KEY,
            campaign_id    bigint,
            ad_group_id    bigint,
            type           text,
            level          text,
            modifier_value integer,
            raw_params     jsonb
        );
    """,
    "ad_performance": """
        CREATE TABLE {ppl}.{staging} (
            date                     date,
            ad_id                    bigint,
            ad_group_id              bigint,
            impressions              integer,
            clicks                   integer,
            cost                     numeric(12,2),
            avg_traffic_volume       numeric(12,2),
            avg_impression_position  numeric(12,2),
            avg_click_position       numeric(12,2),
            avg_effective_bid        numeric(12,2),
            avg_cpc                  numeric(12,2),
            PRIMARY KEY (ad_id, ad_group_id, date)
        );
    """,
    "queries": """
        CREATE TABLE {ppl}.{staging} (
            date             date,
            ad_group_id      bigint,
            query            text,
            criteria         text,
            impressions      integer,
            clicks           integer,
            cost             numeric(12,2),
            is_autotargeting boolean,
            PRIMARY KEY (ad_group_id, date, query, criteria)
        );
    """,
}

_INSERT_SQL = {
    "campaigns": """
        INSERT INTO {ppl}.{staging}
            (id, name, state, status, daily_budget_amount, daily_budget_mode,
             bidding_strategy, time_targeting)
        SELECT id, TRIM(name) AS name, state, status,
               (daily_budget_amount / 1000000.0)::numeric(12,2) AS daily_budget_amount,
               daily_budget_mode,
               bidding_strategy::jsonb AS bidding_strategy,
               time_targeting::jsonb AS time_targeting
        FROM {rdl}.campaigns
        WHERE state = 'ON';
    """,
    "negative_keywords": """
        INSERT INTO {ppl}.{staging} (campaign_id, keyword)
        SELECT nk.campaign_id, TRIM(nk.keyword) AS keyword
        FROM {rdl}.negative_keywords nk
        JOIN {ppl}.campaigns c ON nk.campaign_id = c.id;
    """,
    "ad_groups": """
        INSERT INTO {ppl}.{staging} (id, campaign_id, name, status)
        SELECT g.id, g.campaign_id, TRIM(g.name) AS name, g.status
        FROM {rdl}.ad_groups g
        JOIN {ppl}.campaigns c ON g.campaign_id = c.id;
    """,
    "ads": """
        INSERT INTO {ppl}.{staging}
            (id, campaign_id, ad_group_id, type, status, title, title2, text, href)
        SELECT a.id, a.campaign_id, a.ad_group_id,
               TRIM(a.type) AS type, a.status,
               TRIM(a.title) AS title, a.title2,
               TRIM(a.text) AS text, a.href
        FROM {rdl}.ads a
        JOIN {ppl}.ad_groups g ON a.ad_group_id = g.id;
    """,
    "keywords": """
        INSERT INTO {ppl}.{staging}
            (id, ad_group_id, keyword, state, bid, context_bid,
             strategy_priority, serving_status, is_autotargeting)
        SELECT k.id, k.ad_group_id, TRIM(k.keyword) AS keyword, k.state,
               (k.bid / 1000000.0)::numeric(12,2) AS bid,
               (k.context_bid / 1000000.0)::numeric(12,2) AS context_bid,
               k.strategy_priority,
               k.serving_status,
               CASE WHEN LOWER(k.keyword) LIKE '%---autotargeting%'
                    THEN TRUE ELSE FALSE END AS is_autotargeting
        FROM {rdl}.keywords k
        JOIN {ppl}.ad_groups g ON k.ad_group_id = g.id
        WHERE k.state = 'ON';
    """,
    "keyword_bids_history": """
        INSERT INTO {ppl}.{staging}
            (snapshot_date, keyword_id, ad_group_id, campaign_id,
             search_bid, network_bid,
             bid_100, price_100, bid_85, price_85,
             bid_75, price_75, bid_65, price_65,
             bid_5, price_5)
        SELECT h.snapshot_date, h.keyword_id, h.ad_group_id, h.campaign_id,
               (h.search_bid / 1000000.0)::numeric(12,2)  AS search_bid,
               (h.network_bid / 1000000.0)::numeric(12,2) AS network_bid,
               (h.bid_100 / 1000000.0)::numeric(12,2)     AS bid_100,
               (h.price_100 / 1000000.0)::numeric(12,2)   AS price_100,
               (h.bid_85 / 1000000.0)::numeric(12,2)      AS bid_85,
               (h.price_85 / 1000000.0)::numeric(12,2)    AS price_85,
               (h.bid_75 / 1000000.0)::numeric(12,2)      AS bid_75,
               (h.price_75 / 1000000.0)::numeric(12,2)    AS price_75,
               (h.bid_65 / 1000000.0)::numeric(12,2)      AS bid_65,
               (h.price_65 / 1000000.0)::numeric(12,2)    AS price_65,
               (h.bid_5 / 1000000.0)::numeric(12,2)       AS bid_5,
               (h.price_5 / 1000000.0)::numeric(12,2)     AS price_5
        FROM {rdl}.keyword_bids_history h
        JOIN {ppl}.keywords k ON h.keyword_id = k.id
        JOIN {ppl}.ad_groups g ON h.ad_group_id = g.id
        JOIN {ppl}.campaigns c ON h.campaign_id = c.id
        JOIN {ppl}.calendar cal ON h.snapshot_date = cal.date
        WHERE cal.is_workday = true;
    """,
    "bid_modifiers": """
        INSERT INTO {ppl}.{staging}
            (id, campaign_id, ad_group_id, type, level, modifier_value, raw_params)
        SELECT b.id, b.campaign_id, b.ad_group_id,
               TRIM(b.type) AS type, TRIM(b.level) AS level,
               b.modifier_value,
               NULLIF(b.raw_params::text, '')::jsonb AS raw_params
        FROM {rdl}.bid_modifiers b
        JOIN {ppl}.campaigns c ON b.campaign_id = c.id
        LEFT JOIN {ppl}.ad_groups g ON b.ad_group_id = g.id;
    """,
    "ad_performance": """
        INSERT INTO {ppl}.{staging}
            (date, ad_id, ad_group_id, impressions, clicks, cost,
             avg_traffic_volume, avg_impression_position,
             avg_click_position, avg_effective_bid, avg_cpc)
        SELECT p.date, p.ad_id, p.ad_group_id, p.impressions, p.clicks,
               (p.cost / 1000000.0)::numeric(12,2) AS cost,
               p.avg_traffic_volume::numeric(12,2) AS avg_traffic_volume,
               p.avg_impression_position::numeric(12,2) AS avg_impression_position,
               p.avg_click_position::numeric(12,2) AS avg_click_position,
               (p.avg_effective_bid / 1000000.0)::numeric(12,2) AS avg_effective_bid,
               (p.avg_cpc / 1000000.0)::numeric(12,2) AS avg_cpc
        FROM {rdl}.ad_performance p
        JOIN {ppl}.ads a ON p.ad_id = a.id
        JOIN {ppl}.ad_groups g ON p.ad_group_id = g.id
        JOIN {ppl}.calendar cal ON p.date = cal.date
        WHERE cal.is_workday = true;
    """,
    "queries": """
        INSERT INTO {ppl}.{staging}
            (date, ad_group_id, query, criteria, impressions, clicks, cost, is_autotargeting)
        SELECT q.date, q.ad_group_id, TRIM(q.query) AS query,
               TRIM(q.criteria) AS criteria,
               q.impressions, q.clicks,
               (q.cost / 1000000.0)::numeric(12,2) AS cost,
               CASE WHEN LOWER(TRIM(q.query)) = LOWER(TRIM(q.criteria))
                    THEN TRUE ELSE FALSE END AS is_autotargeting
        FROM {rdl}.queries q
        JOIN {ppl}.ad_groups g ON q.ad_group_id = g.id
        JOIN {ppl}.calendar cal ON q.date = cal.date
        WHERE cal.is_workday = true;
    """,
}

_LOAD_ORDER = [
    "campaigns",
    "negative_keywords",
    "ad_groups",
    "ads",
    "keywords",
    "keyword_bids_history",
    "bid_modifiers",
    "ad_performance",
    "queries",
]


class PplLoader(BaseLoader):
    """Строит PPL-слой SQL-запросами из RDL (фильтры/джойны в БД)."""

    def __init__(self, engine: Engine, rdl_schema: str, ppl_schema: str = "ppl"):
        self.engine = engine
        self.rdl_schema = rdl_schema
        self.ppl_schema = ppl_schema
        self.calendar_builder = CalendarBuilder(ppl_schema)

    def load_all(self):
        try:
            with self.engine.begin() as conn:
                self._create_schema(conn)
                self.calendar_builder.build(conn)
                for table in _LOAD_ORDER:
                    self._load_table(conn, table)
            log.info("Слой PPL успешно загружен (одна транзакция).")
        except SQLAlchemyError as e:
            log.error(f"Ошибка при загрузке PPL: {e}")
            raise

    def _create_schema(self, conn):
        conn.execute(text(
            f"CREATE SCHEMA IF NOT EXISTS {safe_ident(self.ppl_schema)};"
        ))

    def _count(self, conn, table: str) -> int:
        cnt = conn.execute(text(
            f"SELECT COUNT(*) FROM {safe_ident(self.ppl_schema)}.{safe_ident(table)};"
        )).scalar()
        log.info(f"PPL: {table} загружена ({cnt} строк).")
        return cnt

    def _load_table(self, conn, table: str):
        staging = f"{table}__staging"
        ppl = safe_ident(self.ppl_schema)
        rdl = safe_ident(self.rdl_schema)
        stg = safe_ident(staging)

        conn.execute(text(f"DROP TABLE IF EXISTS {ppl}.{stg};"))
        conn.execute(text(_TABLE_DDL[table].format(ppl=ppl, staging=stg)))
        conn.execute(text(_INSERT_SQL[table].format(ppl=ppl, rdl=rdl, staging=stg)))

        conn.execute(text(f"DROP TABLE IF EXISTS {ppl}.{safe_ident(table)};"))
        conn.execute(text(
            f"ALTER TABLE {ppl}.{stg} RENAME TO {safe_ident(table)};"
        ))

        self._count(conn, table)