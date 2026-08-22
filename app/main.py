"""caia-scheduler (STOL-1141, parent STOL-1034): code-driven cron/scheduler
for every recurring CAIA job on the stolution box. Runs 24/7 independent of
the operator's laptop.

Pure code. APScheduler + Postgres job store + FastAPI. LLMs, if used at all,
only run *inside* a handler for a genuinely intelligent decision -- never
here in the scheduling/orchestration layer ([[code-first-ai-only-for-decisions]]).
"""
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import HTMLResponse

from app import circuit_breaker, config, metrics
from app.db import ensure_schema, engine
from app.executor import run_job
from app.loader import load_job_specs, register_jobs

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caia-scheduler")

_scheduler: BackgroundScheduler | None = None
_job_specs_by_name: dict[str, dict] = {}
_last_tick = {"epoch": 0.0}

SCHEDULER_YAML_PATH = str(Path(__file__).resolve().parent.parent / "scheduler.yaml")


def _heartbeat():
    """Runs every 30s so /healthz can prove the scheduler loop is alive."""
    _last_tick["epoch"] = time.time()
    metrics.LAST_TICK_EPOCH.set(_last_tick["epoch"])


@asynccontextmanager
async def _lifespan(app: FastAPI):
    global _scheduler, _job_specs_by_name
    ensure_schema()
    from app.models import metadata as app_metadata

    app_metadata.create_all(engine)

    jobstore = SQLAlchemyJobStore(url=config.SCHEDULER_DB_URL, tablename="apscheduler_jobs", tableschema="scheduler")
    _scheduler = BackgroundScheduler(timezone="UTC", jobstores={"default": jobstore})
    _scheduler.add_job(_heartbeat, "interval", seconds=30, id="_heartbeat", replace_existing=True)

    specs = load_job_specs(SCHEDULER_YAML_PATH)
    _job_specs_by_name = {s["name"]: s for s in specs}
    register_jobs(_scheduler, run_job, specs)

    _scheduler.start()
    _heartbeat()
    logger.info("caia-scheduler started with %d jobs", len(specs))
    yield
    _scheduler.shutdown(wait=False)


app = FastAPI(title="caia-scheduler", version="0.1.0", lifespan=_lifespan)


@app.get("/healthz")
def healthz():
    age = time.time() - _last_tick["epoch"]
    if age > config.HEALTHZ_MAX_TICK_AGE_SECONDS:
        raise HTTPException(status_code=503, detail=f"scheduler tick stale ({age:.0f}s)")
    return {"status": "ok", "service": "caia-scheduler", "ticket": "STOL-1141", "tick_age_seconds": round(age, 1)}


@app.get("/metrics")
def metrics_endpoint() -> Response:
    body, content_type = metrics.render()
    return Response(content=body, media_type=content_type)


@app.get("/jobs.json")
def jobs_json():
    out = []
    for job in _scheduler.get_jobs():
        if job.id == "_heartbeat":
            continue
        spec = _job_specs_by_name.get(job.id, {})
        out.append(
            {
                "name": job.id,
                "description": spec.get("description", ""),
                "cron": spec.get("cron", ""),
                "critical": spec.get("critical", False),
                "next_run": str(job.next_run_time) if job.next_run_time else None,
                "disabled": circuit_breaker.is_disabled(job.id),
            }
        )
    return {"jobs": out, "count": len(out)}


@app.get("/jobs", response_class=HTMLResponse)
def jobs_page():
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import job_executions

    rows_by_job: dict[str, list] = {}
    with SessionLocal() as session:
        result = session.execute(
            select(job_executions).order_by(job_executions.c.started_at.desc()).limit(200)
        ).mappings().all()
        for r in result:
            rows_by_job.setdefault(r["job_name"], []).append(r)

    trs = []
    for job in sorted(_scheduler.get_jobs(), key=lambda j: j.id):
        if job.id == "_heartbeat":
            continue
        spec = _job_specs_by_name.get(job.id, {})
        last_runs = rows_by_job.get(job.id, [])[:3]
        last_str = "; ".join(f"{r['result']}@{r['started_at']}" for r in last_runs) or "no runs yet"
        disabled = circuit_breaker.is_disabled(job.id)
        trs.append(
            f"<tr><td>{job.id}</td><td>{spec.get('cron','')}</td>"
            f"<td>{job.next_run_time}</td><td>{'YES' if disabled else 'no'}</td>"
            f"<td>{last_str}</td></tr>"
        )
    html = (
        "<html><head><title>caia-scheduler jobs</title></head><body>"
        "<h1>caia-scheduler (STOL-1141)</h1>"
        "<table border=1 cellpadding=6><tr><th>name</th><th>cron</th><th>next_run</th>"
        "<th>circuit_open</th><th>last 3 runs</th></tr>" + "".join(trs) + "</table></body></html>"
    )
    return HTMLResponse(html)


@app.post("/jobs/{name}/run-now")
def run_now(name: str):
    spec = _job_specs_by_name.get(name)
    if not spec:
        raise HTTPException(status_code=404, detail="unknown job")
    result = run_job(spec)
    return result


@app.post("/jobs/{name}/reset")
def reset_circuit(name: str):
    if name not in _job_specs_by_name:
        raise HTTPException(status_code=404, detail="unknown job")
    circuit_breaker.reset(name)
    return {"ok": True, "job": name, "circuit": "closed"}


@app.get("/fable/queue/summary")
def fable_queue_summary():
    """Weekly Fable-credit utilization view ([[fable-credit-utilization]]).
    Consumed by caia-hourly-reporter's Friday section."""
    from handlers.fable_queue import queue_summary

    return queue_summary()
