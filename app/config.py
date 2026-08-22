"""Runtime config for caia-scheduler (STOL-1141). Pure code, env-overridable."""
import os

_SCHEDULER_DB_URL_ENV = os.environ.get("SCHEDULER_DB_URL")
if _SCHEDULER_DB_URL_ENV:
    SCHEDULER_DB_URL = _SCHEDULER_DB_URL_ENV
else:
    # Built at runtime from discrete parts so the password (env_file-mounted,
    # never baked into an image/compose literal) doesn't need docker-compose
    # variable substitution, which only expands from the *shell's* env at
    # `docker compose up` time, not from env_file.
    _pg_user = os.environ.get("SCHEDULER_PG_USER", "caia_scheduler")
    _pg_password = os.environ.get("SCHEDULER_PG_PASSWORD", "")
    _pg_host = os.environ.get("SCHEDULER_PG_HOST", "stolution-backstage-postgres")
    _pg_port = os.environ.get("SCHEDULER_PG_PORT", "5432")
    _pg_db = os.environ.get("SCHEDULER_PG_DB", "caia_scheduler")
    SCHEDULER_DB_URL = f"postgresql+psycopg2://{_pg_user}:{_pg_password}@{_pg_host}:{_pg_port}/{_pg_db}"
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "stolution-kafka:9092")
KAFKA_TOPIC_EXECUTIONS = os.environ.get("KAFKA_TOPIC_EXECUTIONS", "caia.scheduler.executions")

TOKEN_TRACKER_URL = os.environ.get("TOKEN_TRACKER_URL", "http://caia-token-tracker:9109")
LITELLM_URL = os.environ.get("LITELLM_URL", "http://litellm:4000")
HOURLY_REPORTER_URL = os.environ.get("HOURLY_REPORTER_URL", "http://caia-hourly-reporter:9110")
MACHINE_SCANNER_URL = os.environ.get("MACHINE_SCANNER_URL", "http://caia-machine-scanner:9110")
MATRIX_VIEW_URL = os.environ.get(
    "MATRIX_VIEW_URL", "http://matrix-view.stolution.internal:18732/api/matrix/snapshot"
)
VAULT_ADDR = os.environ.get("VAULT_ADDR", "http://stolution-vault:8200")
VAULT_TOKEN_FILE = os.environ.get("VAULT_TOKEN_FILE", "/run/vault-ops-token.txt")

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK_INFO", "")
DISCORD_WEBHOOK_P1 = os.environ.get("DISCORD_WEBHOOK_P1", "")

ATLASSIAN_EMAIL = os.environ.get("ATLASSIAN_EMAIL", "")
ATLASSIAN_API_TOKEN = os.environ.get("ATLASSIAN_API_TOKEN", "")
JIRA_BASE_URL = os.environ.get("JIRA_BASE_URL", "https://thivaan.atlassian.net")

GH_TOKEN_SCRIPT = os.environ.get(
    "GH_TOKEN_SCRIPT", "/host-vault-github/pat-current.env"
)
GITHUB_ORG = os.environ.get("GITHUB_ORG", "thivaan")
GITHUB_REPO = os.environ.get("GITHUB_REPO", "stolution")

BACKUP_DIR = os.environ.get("BACKUP_DIR", "/home/s903/stolution/backups")
HOST_BACKUP_SCRIPT = os.environ.get(
    "HOST_BACKUP_SCRIPT", "/host-scripts/backup/backup-databases.sh"
)
COLD_STORAGE_DIR = os.environ.get("COLD_STORAGE_DIR", "/mnt/coldstorage")
BACKUP_RETAIN_DAYS = int(os.environ.get("BACKUP_RETAIN_DAYS", "7"))

LOKI_URL = os.environ.get("LOKI_URL", "http://stolution-loki:3100")
LOKI_RETENTION_DAYS = int(os.environ.get("LOKI_RETENTION_DAYS", "14"))

CERT_HOSTS = os.environ.get(
    "CERT_HOSTS",
    "stolution.com,hub.stolution.com,caia.stolution.com,ssh.stolution.com,temporal.stolution.com",
).split(",")
CERT_WARN_DAYS = int(os.environ.get("CERT_WARN_DAYS", "14"))

KILL_SWITCH_PATH = os.environ.get("KILL_SWITCH_PATH", "/host-tmp/autofactory.paused")

# Reliability defaults (spec)
DEFAULT_TIMEOUT_SECONDS = int(os.environ.get("SCHEDULER_DEFAULT_TIMEOUT_SECONDS", "900"))
DEFAULT_MAX_RETRIES = int(os.environ.get("SCHEDULER_DEFAULT_MAX_RETRIES", "2"))
MISSED_GRACE_MULTIPLIER = float(os.environ.get("SCHEDULER_MISSED_GRACE_MULTIPLIER", "2.0"))
CIRCUIT_BREAKER_THRESHOLD = int(os.environ.get("SCHEDULER_CIRCUIT_BREAKER_THRESHOLD", "5"))

HEALTHZ_MAX_TICK_AGE_SECONDS = int(os.environ.get("HEALTHZ_MAX_TICK_AGE_SECONDS", "120"))
