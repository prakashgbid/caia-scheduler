"""SQLAlchemy engine + APScheduler SQLAlchemyJobStore (Postgres schema "scheduler")."""
import logging

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app import config

logger = logging.getLogger("caia-scheduler.db")

engine = create_engine(config.SCHEDULER_DB_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, future=True)


def ensure_schema() -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS scheduler")
