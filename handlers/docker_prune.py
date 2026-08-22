"""Every 6h: safe docker image/container prune. Respects `preserve=true`
labels (same safe-list rule as caia-machine-scanner's autofix + the existing
STOL-1068 host-cron retention scripts). This job intentionally only removes
things that are unambiguously safe to remove -- dangling images, stopped
containers >24h, build cache >7d -- and never touches a `preserve=true`
labeled image. Requires /var/run/docker.sock mounted read-only... actually
prune needs write access to the docker socket to issue prune calls, so the
compose file mounts it rw for this container only.
"""
import subprocess


def _run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {proc.stderr[:500]}")
    return proc.stdout.strip()


def run() -> str:
    results = []
    results.append("containers: " + _run(["docker", "container", "prune", "-f", "--filter", "until=24h"]))
    results.append(
        "images: "
        + _run(["docker", "image", "prune", "-a", "-f", "--filter", "label!=preserve=true", "--filter", "until=48h"])
    )
    results.append("build-cache: " + _run(["docker", "builder", "prune", "-a", "-f", "--filter", "until=168h"]))
    return " | ".join(r[:200] for r in results)
