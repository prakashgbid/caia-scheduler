"""Loads scheduler.yaml and registers every job with APScheduler.

Missed-job policy: APScheduler's `misfire_grace_time` governs how long a job
may be late and still fire; we set it to (interval * MISSED_GRACE_MULTIPLIER)
so a job missed by more than ~2x its own interval is *skipped* instead of
bursting on restart -- this is the "skip if missed >2x interval" rule from
the spec. coalesce=True collapses any backlog of missed fires into one.
"""
import logging

import yaml
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger("caia-scheduler.loader")


def load_job_specs(path: str) -> list[dict]:
    with open(path) as f:
        data = yaml.safe_load(f)
    return data.get("jobs", [])


def _approx_interval_seconds(cron_expr: str) -> int:
    """Rough interval estimate from a 5-field cron string, used only to size
    the misfire grace window. Not a full cron-frequency solver -- good enough
    to distinguish '*/15 minute' jobs from 'daily' / 'weekly' jobs."""
    minute, hour, dom, _month, dow = cron_expr.split()
    if minute.startswith("*/"):
        return int(minute[2:]) * 60
    if hour.startswith("*/"):
        return int(hour[2:]) * 3600
    if dow != "*":
        return 7 * 86400
    if dom != "*":
        return 30 * 86400
    return 86400  # daily default


def register_jobs(scheduler, run_job_fn, job_specs: list[dict]) -> list[str]:
    from app import config

    registered = []
    for spec in job_specs:
        name = spec["name"]
        cron_expr = spec["cron"]
        trigger = CronTrigger.from_crontab(cron_expr, timezone="UTC")
        interval_s = _approx_interval_seconds(cron_expr)
        misfire_grace = int(interval_s * config.MISSED_GRACE_MULTIPLIER)
        scheduler.add_job(
            run_job_fn,
            trigger=trigger,
            id=name,
            name=name,
            args=[spec],
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=misfire_grace,
        )
        registered.append(name)
        logger.info("registered job=%s cron=%s misfire_grace=%ss", name, cron_expr, misfire_grace)
    return registered
