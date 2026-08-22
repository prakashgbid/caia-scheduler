"""Fable-task queue ([[fable-credit-utilization]], parent STOL-1034).

Keeps the operator's weekly Fable (claude-fable-5) credits from expiring
unused: Mon/Wed/Fri anchor jobs render a task-brief from a prompt scaffold
in tools/fable-prompts/ and insert it into scheduler.fable_task_queue.

Pure code -- no LLM runs here. Fable is only invoked later, by whoever
picks a brief up ([[code-first-ai-only-for-decisions]]). Dedup is per
(iso_week, anchor) so re-runs and scheduler restarts can never
double-queue a week's anchor.
"""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text

from app.db import engine

logger = logging.getLogger("caia-scheduler.fable-queue")

# ro bind mount of the repo inside this container -- same path as on host.
SCAFFOLD_DIR = Path("/home/s903/caia-platform/tools/fable-prompts")

ANCHORS = {
    "weekly_fable_architecture_review": {
        "scaffold": "weekly-architecture-review.md",
        "title": "Weekly architecture review -- deep audit of prior week's merged work",
        "priority": "P1",
    },
    "weekly_fable_midweek_replan": {
        "scaffold": "midweek-replan.md",
        "title": "Mid-week re-plan -- adjust from Monday findings + new tickets",
        "priority": "P2",
    },
    "weekly_fable_retrospective": {
        "scaffold": "friday-retrospective.md",
        "title": "End-of-week retrospective + next-week planning",
        "priority": "P1",
    },
}

_DDL = [
    """
    CREATE TABLE IF NOT EXISTS scheduler.fable_task_queue (
        id            BIGSERIAL PRIMARY KEY,
        created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
        iso_week      TEXT        NOT NULL,
        anchor        TEXT        NOT NULL,
        priority      TEXT        NOT NULL DEFAULT 'P2',
        status        TEXT        NOT NULL DEFAULT 'queued',
        title         TEXT        NOT NULL,
        scaffold_path TEXT        NOT NULL,
        brief         TEXT        NOT NULL,
        picked_at     TIMESTAMPTZ,
        completed_at  TIMESTAMPTZ,
        result_link   TEXT
    )
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS fable_queue_week_anchor
        ON scheduler.fable_task_queue (iso_week, anchor)
    """,
]


def _ensure_table(conn) -> None:
    for stmt in _DDL:
        conn.exec_driver_sql(stmt)


def _iso_week(dt: datetime) -> str:
    return dt.strftime("%G-W%V")


def enqueue(anchor: str) -> str:
    meta = ANCHORS[anchor]
    now = datetime.now(timezone.utc)
    week = _iso_week(now)
    scaffold_path = SCAFFOLD_DIR / meta["scaffold"]
    try:
        scaffold = scaffold_path.read_text()
    except OSError:
        scaffold = f"(scaffold missing on disk: {scaffold_path})"
        logger.warning("fable scaffold missing: %s", scaffold_path)
    brief = (
        f"# Fable task brief -- {meta['title']}\n"
        f"anchor: {anchor}\nweek: {week}\npriority: {meta['priority']}\n"
        f"created: {now.isoformat()}\nscaffold: {scaffold_path}\n\n---\n\n{scaffold}"
    )
    with engine.begin() as conn:
        _ensure_table(conn)
        row = conn.execute(
            text(
                """
                INSERT INTO scheduler.fable_task_queue
                    (iso_week, anchor, priority, title, scaffold_path, brief)
                VALUES (:w, :a, :p, :t, :s, :b)
                ON CONFLICT (iso_week, anchor) DO NOTHING
                RETURNING id
                """
            ),
            {"w": week, "a": anchor, "p": meta["priority"], "t": meta["title"],
             "s": str(scaffold_path), "b": brief},
        ).first()
    if row is None:
        return f"dedup: {anchor} already queued for {week}"
    from handlers import _alert

    _alert.discord_alert(
        f"\U0001F52E **Fable task queued** [{meta['priority']}] {meta['title']} (week {week}).\n"
        f"Brief id={row[0]} in scheduler.fable_task_queue; scaffold `{meta['scaffold']}`.\n"
        f"Summary: http://localhost:9150/fable/queue/summary"
    )
    return f"queued id={row[0]} anchor={anchor} week={week}"


def check_stale_and_escalate() -> str:
    """[[fable-credit-utilization]] escalation: if the two previous ISO weeks
    both ended with zero briefs picked/done, raise a P1 -- quota is rotting."""
    now = datetime.now(timezone.utc)
    prev_weeks = [_iso_week(now - timedelta(weeks=i)) for i in (1, 2)]
    with engine.begin() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            text(
                """
                SELECT iso_week,
                       count(*) FILTER (WHERE status IN ('picked', 'done')) AS used,
                       count(*) AS total
                FROM scheduler.fable_task_queue
                WHERE iso_week = ANY(:weeks)
                GROUP BY iso_week
                """
            ),
            {"weeks": prev_weeks},
        ).all()
    by_week = {r[0]: r for r in rows}
    # A week only counts as "wasted" if briefs existed and none were used.
    wasted = [w for w in prev_weeks if w in by_week and by_week[w][1] == 0]
    if len(wasted) >= 2:
        from app import config
        from handlers import _alert

        _alert.discord_alert(
            "\U0001F6A8 **Fable quota unused 2 weeks in a row** "
            f"({', '.join(wasted)}). Weekly Fable credits are expiring. "
            "Pick any brief from scheduler.fable_task_queue or a make-up task "
            "from tools/fable-prompts/ this weekend.",
            webhook=config.DISCORD_WEBHOOK_P1,
        )
        return f"escalated: unused weeks {wasted}"
    return f"ok: prior-week usage {[ (w, by_week.get(w) and by_week[w][1]) for w in prev_weeks ]}"


def queue_summary() -> dict:
    """Deterministic weekly utilization view. Consumed by caia-hourly-reporter's
    Friday section and by the operator directly. Utilization is measured by
    anchors actually picked up -- intentionally NOT a rigid token quota."""
    now = datetime.now(timezone.utc)
    week = _iso_week(now)
    with engine.begin() as conn:
        _ensure_table(conn)
        rows = conn.execute(
            text(
                """
                SELECT anchor, priority, status, title, scaffold_path, created_at
                FROM scheduler.fable_task_queue
                WHERE iso_week = :w
                ORDER BY created_at
                """
            ),
            {"w": week},
        ).mappings().all()
    scheduled = len(ANCHORS)
    done = sum(1 for r in rows if r["status"] in ("picked", "done"))
    open_briefs = [
        {"anchor": r["anchor"], "priority": r["priority"], "title": r["title"]}
        for r in rows if r["status"] == "queued"
    ]
    menu = sorted(p.name for p in SCAFFOLD_DIR.glob("*.md")) if SCAFFOLD_DIR.exists() else []
    anchor_scaffolds = {m["scaffold"] for m in ANCHORS.values()}
    return {
        "iso_week": week,
        "anchors_scheduled_per_week": scheduled,
        "queued_this_week": len(rows),
        "picked_or_done_this_week": done,
        "utilization_pct": round(done / scheduled * 100) if scheduled else 0,
        "open_briefs": open_briefs,
        "makeup_menu": [m for m in menu if m not in anchor_scaffolds],
    }
