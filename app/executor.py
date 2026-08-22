"""Job execution wrapper: timeout, retry+backoff, circuit-breaker, kill-switch,
Kafka event publish, Prometheus metrics, Postgres execution history.

This is the single chokepoint every scheduled job runs through -- APScheduler
never calls a handler directly, it calls run_job() below.
"""
import importlib
import logging
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError

from sqlalchemy import insert, update

from app import circuit_breaker, config, kafka_client, killswitch, metrics
from app.db import SessionLocal
from app.models import job_executions, job_state, now_utc

logger = logging.getLogger("caia-scheduler.executor")

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="caia-job")


def _record_state_scheduled_run(job_name: str, when) -> None:
    with SessionLocal() as session:
        conn = session.connection()
        exists = conn.execute(job_state.select().where(job_state.c.job_name == job_name)).first()
        if exists:
            conn.execute(
                update(job_state).where(job_state.c.job_name == job_name).values(last_scheduled_run_at=when)
            )
        else:
            conn.execute(insert(job_state).values(job_name=job_name, last_scheduled_run_at=when))
        session.commit()


def _write_execution(job_name, started_at, finished_at, result, attempt, detail) -> None:
    with SessionLocal() as session:
        conn = session.connection()
        conn.execute(
            insert(job_executions).values(
                job_name=job_name,
                started_at=started_at,
                finished_at=finished_at,
                result=result,
                attempt=attempt,
                detail=(detail or "")[:8000],
            )
        )
        session.commit()


def _publish_and_meter(job_name, result, duration_s, detail):
    metrics.JOB_RUNS_TOTAL.labels(name=job_name, result=result).inc()
    metrics.JOB_DURATION_SECONDS.labels(name=job_name).observe(duration_s)
    kafka_client.publish_execution(
        {
            "job_name": job_name,
            "result": result,
            "duration_seconds": duration_s,
            "detail": (detail or "")[:2000],
            "ts": now_utc().isoformat(),
        }
    )


def _load_handler(handler_module: str):
    mod = importlib.import_module(handler_module)
    if not hasattr(mod, "run"):
        raise AttributeError(f"{handler_module} has no run() function")
    return mod.run


def run_job(job_spec: dict) -> dict:
    """job_spec: one entry from scheduler.yaml (dict). Called by APScheduler."""
    name = job_spec["name"]
    timeout_s = job_spec.get("timeout_seconds", config.DEFAULT_TIMEOUT_SECONDS)
    max_retries = job_spec.get("max_retries", config.DEFAULT_MAX_RETRIES)
    critical = job_spec.get("critical", False)
    handler_module = job_spec["handler_module"]

    started_at = now_utc()
    _record_state_scheduled_run(name, started_at)

    if not critical and killswitch.is_paused():
        _write_execution(name, started_at, now_utc(), "skipped_killswitch", 1, "autofactory.paused present")
        _publish_and_meter(name, "skipped_killswitch", 0.0, "kill-switch active")
        return {"ok": True, "result": "skipped_killswitch"}

    if circuit_breaker.is_disabled(name):
        _write_execution(name, started_at, now_utc(), "circuit_open", 1, "circuit breaker open")
        _publish_and_meter(name, "circuit_open", 0.0, "circuit breaker open")
        return {"ok": False, "result": "circuit_open"}

    handler = _load_handler(handler_module)

    last_exc = None
    for attempt in range(1, max_retries + 2):  # first try + retries
        t0 = time.monotonic()
        attempt_started = now_utc()
        try:
            future = _pool.submit(handler)
            detail = future.result(timeout=timeout_s)
            duration = time.monotonic() - t0
            _write_execution(name, attempt_started, now_utc(), "ok", attempt, str(detail))
            _publish_and_meter(name, "ok", duration, str(detail))
            circuit_breaker.record_success(name)
            return {"ok": True, "result": "ok", "detail": detail}
        except FutureTimeoutError:
            duration = time.monotonic() - t0
            last_exc = f"timeout after {timeout_s}s"
            _write_execution(name, attempt_started, now_utc(), "timeout", attempt, last_exc)
            _publish_and_meter(name, "timeout", duration, last_exc)
        except Exception as exc:  # noqa: BLE001 - a handler failure must never crash the scheduler
            duration = time.monotonic() - t0
            last_exc = f"{type(exc).__name__}: {exc}"
            logger.exception("job %s attempt %s failed", name, attempt)
            _write_execution(name, attempt_started, now_utc(), "error", attempt, last_exc)
            _publish_and_meter(name, "error", duration, last_exc)

        if attempt <= max_retries:
            backoff = min(60, (2 ** attempt))
            time.sleep(backoff)

    newly_disabled = circuit_breaker.record_failure(name)
    if newly_disabled:
        from handlers import _alert  # local import to avoid handler import cycles at module load

        _alert.discord_alert(
            f":red_circle: **circuit breaker OPEN** for scheduler job `{name}` "
            f"after {config.CIRCUIT_BREAKER_THRESHOLD} consecutive failures. Last error: {last_exc}"
        )
    return {"ok": False, "result": "error", "detail": last_exc}
