"""Hourly Jira report (STOL-1117 service). caia-hourly-reporter's own
internal APScheduler cron has been removed (see that service's app/main.py) --
caia-scheduler is now the single owner of *when* this runs; the service
itself only exposes POST /run and stays pure API+business-logic, no LLM."""
import httpx

from app import config


def run() -> str:
    resp = httpx.post(f"{config.HOURLY_REPORTER_URL}/run", timeout=280.0)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok", False):
        raise RuntimeError(f"hourly-reporter /run reported failure: {data}")
    return f"discord_ok={data.get('discord_ok')}"
