"""Shared Discord alert helper for handlers.

Wraps caia-discord-alert (https://github.com/prakashgbid/caia-discord-alert),
extracted from this exact module in the Wave 1 OSS split. Same call
contract as before (`discord_alert(message, webhook=None)`) so every
existing handler keeps working unchanged; the webhook URL still resolves
from DISCORD_WEBHOOK_URL / DISCORD_WEBHOOK_INFO via app.config, matching
`all-credentials-in-vault` (the value itself is Vault-synced into the
container's env_file, never hardcoded here or in caia-discord-alert).
"""
import logging

from caia_discord_alert import send

from app import config

logger = logging.getLogger("caia-scheduler.alert")


def discord_alert(message: str, webhook: str | None = None) -> bool:
    url = webhook or config.DISCORD_WEBHOOK_URL
    if not url:
        logger.warning("no discord webhook configured, dropping alert: %s", message)
        return False
    ok = send(message, webhook=url)
    if not ok:
        logger.warning("discord alert post failed for message: %s", message[:120])
    return ok
