"""Weekly Sun 04:00 UTC: full system backup to /mnt/coldstorage (13TB
external-class mount, confirmed present on s903). Archives the DB backup
directory + the caia-platform repo working tree (excluding .git objects
already mirrored via git remotes) into a dated tarball, then prunes
coldstorage backups older than 8 weeks."""
import glob
import os
import subprocess
import time

from app import config

RETAIN_WEEKS = 8
RETAIN_SECONDS = RETAIN_WEEKS * 7 * 86400


def run() -> str:
    date_tag = time.strftime("%Y%m%d")
    dest_dir = os.path.join(config.COLD_STORAGE_DIR, "weekly-full-backup")
    os.makedirs(dest_dir, exist_ok=True)
    archive_path = os.path.join(dest_dir, f"stolution-full-{date_tag}.tar.gz")

    sources = [p for p in [config.BACKUP_DIR, "/home/s903/caia-platform"] if os.path.isdir(p)]
    if not sources:
        raise RuntimeError("no source directories available to archive")

    cmd = ["tar", "-czf", archive_path, "--exclude=.git"] + sources
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=7000)
    if proc.returncode != 0:
        raise RuntimeError(f"tar failed rc={proc.returncode}: {proc.stderr[-500:]}")

    removed = 0
    now = time.time()
    for path in glob.glob(os.path.join(dest_dir, "stolution-full-*.tar.gz")):
        if path != archive_path and now - os.path.getmtime(path) > RETAIN_SECONDS:
            os.remove(path)
            removed += 1

    size_mb = os.path.getsize(archive_path) / (1024 * 1024)
    return f"archive={archive_path} size={size_mb:.1f}MB pruned={removed}"
