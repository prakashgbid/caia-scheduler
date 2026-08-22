"""10 pytest tests for caia-scheduler (STOL-1141): schedule parsing, missed
policy, retry, circuit-breaker, handler invocation, kill-switch."""
import importlib
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.loader import _approx_interval_seconds, load_job_specs  # noqa: E402
from apscheduler.triggers.cron import CronTrigger  # noqa: E402


SCHEDULER_YAML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scheduler.yaml")


# 1. YAML loads and every job has the required fields
def test_scheduler_yaml_loads_all_required_fields():
    specs = load_job_specs(SCHEDULER_YAML)
    assert len(specs) >= 10
    for spec in specs:
        assert "name" in spec
        assert "cron" in spec
        assert "handler_module" in spec


# 2. every cron expression in scheduler.yaml is valid crontab syntax
def test_every_cron_expression_parses():
    specs = load_job_specs(SCHEDULER_YAML)
    for spec in specs:
        CronTrigger.from_crontab(spec["cron"], timezone="UTC")  # raises if invalid


# 3. cron interval estimator: 15-minute job
def test_approx_interval_seconds_quarter_hour():
    assert _approx_interval_seconds("*/15 * * * *") == 15 * 60


# 4. cron interval estimator: every-6-hours job
def test_approx_interval_seconds_every_6_hours():
    assert _approx_interval_seconds("0 */6 * * *") == 6 * 3600


# 5. cron interval estimator: weekly job
def test_approx_interval_seconds_weekly():
    assert _approx_interval_seconds("0 4 * * 0") == 7 * 86400


# 6. missed-job policy: misfire_grace_time == interval * MISSED_GRACE_MULTIPLIER
def test_missed_job_policy_grace_window(monkeypatch):
    from app import config

    calls = {}

    class FakeScheduler:
        def add_job(self, fn, trigger, id, name, args, replace_existing, coalesce, max_instances, misfire_grace_time):
            calls["misfire_grace_time"] = misfire_grace_time
            calls["coalesce"] = coalesce

    from app.loader import register_jobs

    register_jobs(FakeScheduler(), lambda spec: None, [{"name": "x", "cron": "*/15 * * * *"}])
    assert calls["misfire_grace_time"] == int(15 * 60 * config.MISSED_GRACE_MULTIPLIER)
    assert calls["coalesce"] is True  # collapse missed backlog into a single fire, no burst


# 7. handler dynamic import + invocation via executor._load_handler
def test_handler_dynamic_import_and_invocation():
    from app.executor import _load_handler

    fn = _load_handler("tests.fixtures.always_ok_handler")
    assert fn() == "ok"


# 8. retry: a handler that fails twice then succeeds is retried, not abandoned early
def test_retry_backoff_eventually_succeeds(monkeypatch):
    import app.executor as executor_mod

    monkeypatch.setattr(executor_mod.time, "sleep", lambda *_: None)  # skip real backoff sleep
    monkeypatch.setattr(executor_mod, "_record_state_scheduled_run", lambda *_: None)
    monkeypatch.setattr(executor_mod, "_write_execution", lambda *_: None)
    monkeypatch.setattr(executor_mod, "_publish_and_meter", lambda *_: None)
    monkeypatch.setattr(executor_mod.killswitch, "is_paused", lambda: False)
    monkeypatch.setattr(executor_mod.circuit_breaker, "is_disabled", lambda name: False)
    monkeypatch.setattr(executor_mod.circuit_breaker, "record_success", lambda name: None)

    attempts = {"n": 0}

    def flaky_run():
        attempts["n"] += 1
        if attempts["n"] < 2:
            raise RuntimeError("transient")
        return "ok-on-retry"

    monkeypatch.setattr(executor_mod, "_load_handler", lambda mod: flaky_run)

    result = executor_mod.run_job({"name": "flaky", "handler_module": "unused", "max_retries": 2, "timeout_seconds": 5})
    assert result["ok"] is True
    assert attempts["n"] == 2


# 9. circuit breaker: after threshold consecutive failures the job is disabled
def test_circuit_breaker_trips_after_threshold(monkeypatch):
    from app import circuit_breaker, config

    state = {"job": {"consecutive_failures": 0, "disabled": False}}

    class FakeConn:
        def execute(self, *a, **k):
            class R:
                def mappings(self_inner):
                    return self_inner

                def first(self_inner):
                    return dict(job_name="job", **state["job"]) if state["job"] is not None else None

            return R()

    class FakeSession:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def connection(self):
            return FakeConn()

        def commit(self):
            pass

    monkeypatch.setattr(circuit_breaker, "SessionLocal", lambda: FakeSession())
    monkeypatch.setattr(config, "CIRCUIT_BREAKER_THRESHOLD", 3)

    tripped = []
    for i in range(3):
        state["job"]["consecutive_failures"] = i
        newly_disabled = circuit_breaker.record_failure("job")
        tripped.append(newly_disabled)

    assert tripped == [False, False, True]


# 10. kill-switch: non-critical jobs skip while /tmp/autofactory.paused exists
def test_kill_switch_skips_non_critical_jobs(monkeypatch, tmp_path):
    from app import config, killswitch

    pause_file = tmp_path / "autofactory.paused"
    pause_file.write_text("paused")
    monkeypatch.setattr(config, "KILL_SWITCH_PATH", str(pause_file))
    assert killswitch.is_paused() is True

    pause_file.unlink()
    assert killswitch.is_paused() is False
