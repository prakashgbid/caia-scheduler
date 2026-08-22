"""Weekly Sun 05:00 UTC: orphaned-branch / stale-PR audit, per
[[trunk-based-single-branch]] (only main + stage are long-lived; develop was
deleted and must not come back). Fetches a fresh GitHub token via the
Vault-backed pat-current.env script (never a raw token on disk) and lists
branches with no open PR and no commits in the last 30 days."""
import subprocess
import time

import httpx

from app import config
from handlers._alert import discord_alert

STALE_DAYS = 30


def _fresh_github_token() -> str:
    proc = subprocess.run(["bash", config.GH_TOKEN_SCRIPT], capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise RuntimeError(f"could not fetch GitHub token: {proc.stderr[-300:]}")
    token = None
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("export GH_TOKEN=") or line.startswith("export GITHUB_TOKEN="):
            token = line.split("=", 1)[1].strip('"')
            break
    if not token:
        raise RuntimeError("GitHub token script produced no GH_TOKEN/GITHUB_TOKEN")
    return token


def run() -> str:
    token = _fresh_github_token()
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    base = f"https://api.github.com/repos/{config.GITHUB_ORG}/{config.GITHUB_REPO}"

    branches = httpx.get(f"{base}/branches", headers=headers, params={"per_page": 100}, timeout=30.0)
    branches.raise_for_status()
    branch_names = {b["name"] for b in branches.json()} - {"main", "stage"}

    open_prs = httpx.get(f"{base}/pulls", headers=headers, params={"state": "open", "per_page": 100}, timeout=30.0)
    open_prs.raise_for_status()
    branches_with_open_pr = {pr["head"]["ref"] for pr in open_prs.json()}

    orphaned = sorted(branch_names - branches_with_open_pr)

    stale = []
    now = time.time()
    for name in orphaned[:50]:  # cap API calls per run
        commit = httpx.get(f"{base}/commits/{name}", headers=headers, timeout=20.0)
        if commit.status_code != 200:
            continue
        commit_date = commit.json()["commit"]["committer"]["date"]
        import datetime as _dt

        age_days = (now - _dt.datetime.fromisoformat(commit_date.replace("Z", "+00:00")).timestamp()) / 86400
        if age_days > STALE_DAYS:
            stale.append(f"{name} ({age_days:.0f}d)")

    if stale:
        discord_alert(
            f":broom: **weekly-pr-audit**: {len(stale)} orphaned branch(es) with no open PR, "
            f">{STALE_DAYS}d stale:\n" + "\n".join(stale[:20])
        )
    return f"orphaned_no_open_pr={len(orphaned)} stale_gt_{STALE_DAYS}d={len(stale)}"
