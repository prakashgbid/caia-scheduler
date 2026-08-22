"""Machine scanner (STOL-1116 service). Previously triggered by a host
crontab line pointing at apps/caia-machine-scanner/ops/cron.sh, which does
not exist on disk -- that cron entry has been silently dead. caia-scheduler
now owns the trigger via the service's real endpoint, POST /scan/run."""
import httpx

from app import config


def run() -> str:
    resp = httpx.post(f"{config.MACHINE_SCANNER_URL}/scan/run", timeout=590.0)
    resp.raise_for_status()
    data = resp.json()
    return f"status={data.get('status', 'unknown')}"
