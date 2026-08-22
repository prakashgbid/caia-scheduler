"""Every 15 min: token-tracker (+ LiteLLM, if reachable) spend snapshot to
Discord. Pure aggregation + formatting -- no LLM call in this handler."""
import httpx

from app import config
from handlers._alert import discord_alert


def _fetch_json(url: str) -> dict | None:
    try:
        resp = httpx.get(url, timeout=15.0)
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def run() -> str:
    tracker = _fetch_json(f"{config.TOKEN_TRACKER_URL}/spend/hourly") or _fetch_json(
        f"{config.TOKEN_TRACKER_URL}/spend/today"
    )
    litellm = _fetch_json(f"{config.LITELLM_URL}/spend/logs")

    lines = ["**caia-scheduler cost report**"]
    if tracker:
        lines.append(f"token-tracker: {tracker}")
    else:
        lines.append("token-tracker: unreachable")
    if litellm is not None:
        lines.append(f"litellm: {litellm}")
    message = "\n".join(lines)[:1900]
    discord_alert(message)
    return f"tracker_ok={tracker is not None} litellm_ok={litellm is not None}"
