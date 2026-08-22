# caia-scheduler

A cron/scheduler service for the CAIA platform, built with APScheduler, Postgres-backed persistent job store, and FastAPI HTTP API. AI logic resides only in individual job handlers; scheduling/orchestration is purely code-based.

## Features
- **24/7 Operation**: Runs independently on host without operator intervention.
- **Endpoints**:
  - `GET /healthz`: Health check.
  - `GET /metrics`: Prometheus metrics.
  - `GET /jobs.json`/`GET /jobs`: Job list (JSON/HTML dashboard).
  - `POST /jobs/{name}/run-now`: Manual job execution.
  - `POST /jobs/{name}/reset`: Reset circuit breaker.
  - `GET /fable/queue/summary`: Queue summary.
- **Job Declaration**: Defined in `scheduler.yaml` (cron string, handler path, timeout, retries, critical flag).
- **Built-in Handlers**: ~16 handlers (e.g., Jira reports, health scans, Discord alerts, backups, cert checks).
- **Reliability**:
  - Per-job circuit breakers (reset via API).
  - Max retries per job.
  - Kill-switch file (`KILL_SWITCH_PATH`) skips non-critical jobs during engagement; critical jobs (backups, cert checks) always run.
- **Discord Alerts**: Uses `caia-discord-alert` package.
- **License**: Apache-2.0. Status: Alpha (contributions blocked until Stable v1.0.0).

## Quickstart
1. Clone repo.
2. Run `docker compose -f docker-compose.example.yml up --build`.
3. Verify with `curl http://localhost:9150/healthz` and `curl http://localhost:9150/jobs`.

## Configuration
- Env vars loaded from `env_file` (e.g., `SCHEDULER_PG_*`, `DISCORD_WEBHOOK_URL`, `KILL_SWITCH_PATH`).
- Full list in `docker-compose.example.yml`.

## Cross-repo CAIA Dependencies
- `caia-discord-alert` (used in handlers/_alert.py).
- Optional extras (install via `pip install -e ".[integrations]"`):
  - `caia-vault-client`
  - `caia-safety`
  - `caia-metrics`
  - `caia-health`
  - `caia-jira-client`
- All published at `github.com/prakashgbid/<name>`.

## Architecture
- `app/main.py`: FastAPI + APScheduler lifecycle.
- `app/loader.py`: Parses `scheduler.yaml`.
- `app/executor.py`: Manages job execution (timeout, retries, circuit breaker).
- `app/db.py`: SQLAlchemy engine and schema.
- `handlers/`: Individual Python modules per job (must expose `run()` function).
