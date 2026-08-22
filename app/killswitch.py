"""Kill-switch: /tmp/autofactory.paused (mounted read-only into this container).
Non-critical jobs skip while the file exists; critical jobs (backups, cert
checks, vault health) always run regardless."""
import os

from app import config


def is_paused() -> bool:
    return os.path.exists(config.KILL_SWITCH_PATH)
