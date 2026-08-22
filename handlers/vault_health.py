"""Daily 07:00 UTC: Vault unsealed-status + AppRole health check."""
import httpx

from app import config
from handlers._alert import discord_alert


def run() -> str:
    try:
        resp = httpx.get(f"{config.VAULT_ADDR}/v1/sys/health", timeout=10.0)
        data = resp.json()
    except Exception as exc:
        discord_alert(f":red_circle: **vault-health-check**: Vault unreachable: {exc}")
        raise

    sealed = data.get("sealed", True)
    initialized = data.get("initialized", False)
    if sealed or not initialized:
        discord_alert(
            f":red_circle: **vault-health-check**: sealed={sealed} initialized={initialized} -- ACTION NEEDED"
        )
        raise RuntimeError(f"vault unhealthy: sealed={sealed} initialized={initialized}")

    approle_ok = False
    try:
        with open("/home/s903/.stolution-vault/claude-orchestrator-approle.env") as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        login = httpx.post(
            f"{config.VAULT_ADDR}/v1/auth/approle/login",
            json={"role_id": env.get("ROLE_ID"), "secret_id": env.get("SECRET_ID")},
            timeout=10.0,
        )
        approle_ok = login.status_code == 200
    except Exception:
        approle_ok = False

    if not approle_ok:
        discord_alert(":warning: **vault-health-check**: claude-orchestrator AppRole login failed")

    return f"sealed={sealed} initialized={initialized} approle_login_ok={approle_ok}"
