"""Job-run history + circuit-breaker state, persisted in Postgres schema `scheduler`.

Separate from the APScheduler SQLAlchemyJobStore's own tables (which live
in the same schema and hold the "what to run when" definitions). These
tables hold "what happened when it ran" and the reliability bookkeeping.
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, MetaData, String, Table, Text

metadata = MetaData(schema="scheduler")

job_executions = Table(
    "job_executions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("job_name", String(128), nullable=False),
    Column("started_at", DateTime(timezone=True), nullable=False),
    Column("finished_at", DateTime(timezone=True), nullable=True),
    Column("result", String(32), nullable=False),  # ok | error | timeout | skipped_missed | skipped_killswitch | circuit_open
    Column("attempt", Integer, nullable=False, default=1),
    Column("detail", Text, nullable=True),
)

job_state = Table(
    "job_state",
    metadata,
    Column("job_name", String(128), primary_key=True),
    Column("consecutive_failures", Integer, nullable=False, default=0),
    Column("disabled", Boolean, nullable=False, default=False),
    Column("disabled_at", DateTime(timezone=True), nullable=True),
    Column("last_success_at", DateTime(timezone=True), nullable=True),
    Column("last_scheduled_run_at", DateTime(timezone=True), nullable=True),
)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
