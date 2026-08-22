"""Every 30 min: alert if the matrix-view snapshot is >5 min stale.
Pure freshness check -- compares the snapshot's own timestamp to now."""
import time
from datetime import datetime, timezone

import httpx

from app import config
from handlers._alert import discord_alert

STALE_THRESHOLD_SECONDS = 5 * 60


def _parse_ts(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def run() -> str:
    try:
        resp = httpx.get(config.MATRIX_VIEW_URL, timeout=15.0)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        discord_alert(f":warning: matrix-view snapshot unreachable: {exc}")
        return f"unreachable: {exc}"

    ts = _parse_ts(data.get("generated_at") or data.get("timestamp") or data.get("ts"))
    if ts is None:
        discord_alert(":warning: matrix-view snapshot has no parseable timestamp field")
        return "no timestamp field"

    age = time.time() - ts
    if age > STALE_THRESHOLD_SECONDS:
        discord_alert(f":warning: matrix-view snapshot is stale: {age:.0f}s old (threshold {STALE_THRESHOLD_SECONDS}s)")
        return f"stale age={age:.0f}s"
    return f"fresh age={age:.0f}s"
