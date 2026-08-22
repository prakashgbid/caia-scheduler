"""Circuit breaker: disable + alert after N consecutive failures for a job.
State persisted in scheduler.job_state so it survives restarts."""
import logging

from sqlalchemy import insert, select, update

from app import config, metrics
from app.db import SessionLocal
from app.models import job_state, now_utc

logger = logging.getLogger("caia-scheduler.circuit_breaker")


def _get_or_create(conn, job_name: str) -> dict:
    row = conn.execute(select(job_state).where(job_state.c.job_name == job_name)).mappings().first()
    if row:
        return dict(row)
    conn.execute(insert(job_state).values(job_name=job_name, consecutive_failures=0, disabled=False))
    return {"job_name": job_name, "consecutive_failures": 0, "disabled": False}


def is_disabled(job_name: str) -> bool:
    with SessionLocal() as session:
        row = _get_or_create(session.connection(), job_name)
        session.commit()
        return bool(row.get("disabled", False))


def record_success(job_name: str) -> None:
    with SessionLocal() as session:
        conn = session.connection()
        _get_or_create(conn, job_name)
        conn.execute(
            update(job_state)
            .where(job_state.c.job_name == job_name)
            .values(consecutive_failures=0, last_success_at=now_utc())
        )
        session.commit()


def record_failure(job_name: str) -> bool:
    """Returns True if this failure just tripped the breaker (newly disabled)."""
    with SessionLocal() as session:
        conn = session.connection()
        row = _get_or_create(conn, job_name)
        failures = row["consecutive_failures"] + 1
        newly_disabled = failures >= config.CIRCUIT_BREAKER_THRESHOLD and not row["disabled"]
        values = {"consecutive_failures": failures}
        if newly_disabled:
            values["disabled"] = True
            values["disabled_at"] = now_utc()
        conn.execute(update(job_state).where(job_state.c.job_name == job_name).values(**values))
        session.commit()
        if newly_disabled:
            metrics.JOBS_DISABLED.inc()
            logger.error(
                "circuit breaker OPEN for job=%s after %s consecutive failures", job_name, failures
            )
        return newly_disabled


def reset(job_name: str) -> None:
    """Manual re-enable (operator action via /jobs/{name}/reset)."""
    with SessionLocal() as session:
        conn = session.connection()
        _get_or_create(conn, job_name)
        conn.execute(
            update(job_state)
            .where(job_state.c.job_name == job_name)
            .values(disabled=False, consecutive_failures=0)
        )
        session.commit()
