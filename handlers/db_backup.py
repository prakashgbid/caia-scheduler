"""Daily 02:00 UTC: DB backup + prune backups older than BACKUP_RETAIN_DAYS.
Reuses the existing, already-battle-tested backup-databases.sh (bind-mounted
read-only from /home/s903/stolution/scripts/backup) rather than
reimplementing pg_dump/redis SAVE/clickhouse backup logic from scratch
([[stolution-reuse-doctrine]]). This handler adds the >7d prune step on top,
since the host script itself defaults to a 30d retention."""
import glob
import os
import subprocess
import time

from app import config

RETAIN_SECONDS = config.BACKUP_RETAIN_DAYS * 86400


def _prune_old(pattern: str) -> int:
    removed = 0
    now = time.time()
    for path in glob.glob(pattern):
        try:
            if now - os.path.getmtime(path) > RETAIN_SECONDS:
                os.remove(path)
                removed += 1
        except OSError:
            continue
    return removed


def run() -> str:
    proc = subprocess.run(["bash", config.HOST_BACKUP_SCRIPT], capture_output=True, text=True, timeout=1750)
    if proc.returncode != 0:
        raise RuntimeError(f"backup-databases.sh exit={proc.returncode} stderr={proc.stderr[-500:]}")

    removed = 0
    removed += _prune_old(f"{config.BACKUP_DIR}/postgres/*.sql.gz")
    removed += _prune_old(f"{config.BACKUP_DIR}/redis/*.rdb")
    removed += _prune_old(f"{config.BACKUP_DIR}/clickhouse/*.tar.gz")
    return f"backup ok, pruned {removed} files older than {config.BACKUP_RETAIN_DAYS}d"
