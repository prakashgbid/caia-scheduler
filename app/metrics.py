"""Prometheus metrics for caia-scheduler."""
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

JOB_RUNS_TOTAL = Counter(
    "scheduler_job_runs_total", "Total job run attempts", ["name", "result"]
)
JOB_DURATION_SECONDS = Histogram(
    "scheduler_job_duration_seconds", "Job execution duration", ["name"]
)
LAST_TICK_EPOCH = Gauge("scheduler_last_tick_epoch_seconds", "Last scheduler heartbeat tick")
JOBS_DISABLED = Gauge("scheduler_jobs_disabled", "Jobs currently circuit-broken/disabled")


def render():
    return generate_latest(), CONTENT_TYPE_LATEST
