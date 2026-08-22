"""Daily 06:00 UTC: Let's Encrypt / CF Access certificate expiry check for
every domain in CERT_HOSTS. Alerts to Discord if any cert expires within
CERT_WARN_DAYS."""
import socket
import ssl
from datetime import datetime, timezone

from app import config
from handlers._alert import discord_alert


def _expiry_days(host: str, port: int = 443, timeout: float = 10.0) -> float:
    ctx = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
            cert = ssock.getpeercert()
    not_after = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    return (not_after - datetime.now(timezone.utc)).total_seconds() / 86400.0


def run() -> str:
    results = []
    warnings = []
    for host in config.CERT_HOSTS:
        host = host.strip()
        if not host:
            continue
        try:
            days = _expiry_days(host)
            results.append(f"{host}={days:.1f}d")
            if days < config.CERT_WARN_DAYS:
                warnings.append(f"{host} expires in {days:.1f}d")
        except Exception as exc:
            results.append(f"{host}=ERROR({exc})")
            warnings.append(f"{host} check failed: {exc}")

    if warnings:
        discord_alert(":warning: **certificate-expiry-check**\n" + "\n".join(warnings))
    return "; ".join(results)
