"""Daily 03:00 UTC: enforce 14d Loki log retention. Loki's compactor is the
mechanism that actually deletes chunks past retention_period; this handler
verifies the compactor's configured retention matches the 14d policy and
reports current storage stats, alerting if config drifts from policy
(the config itself lives in the Loki deployment's config file, not something
a job handler should silently rewrite -- config drift gets alerted, not
auto-patched, per [[no-temporary-work]])."""
import httpx

from app import config
from handlers._alert import discord_alert


def run() -> str:
    try:
        resp = httpx.get(f"{config.LOKI_URL}/config", timeout=15.0)
        resp.raise_for_status()
    except Exception as exc:
        discord_alert(f":warning: loki-retention-prune: Loki /config unreachable: {exc}")
        return f"unreachable: {exc}"

    text = resp.text
    expected = f"{config.LOKI_RETENTION_DAYS * 24}h"
    if "retention_period" in text and expected not in text:
        discord_alert(
            f":warning: Loki retention_period does not show expected {expected} "
            f"(policy: {config.LOKI_RETENTION_DAYS}d) -- check compactor config"
        )
        return f"drift: expected {expected} not found in /config"

    try:
        httpx.post(f"{config.LOKI_URL}/compactor/ring", timeout=5.0)
    except Exception:
        pass  # best-effort nudge only; compactor runs on its own interval regardless

    return f"retention policy verified at {config.LOKI_RETENTION_DAYS}d"
