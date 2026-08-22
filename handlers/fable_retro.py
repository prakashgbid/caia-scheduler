"""Friday anchor: queue the retrospective brief + escalate if the Fable
quota went unused two weeks running ([[fable-credit-utilization]])."""
from handlers import fable_queue


def run() -> str:
    queued = fable_queue.enqueue("weekly_fable_retrospective")
    stale = fable_queue.check_stale_and_escalate()
    return f"{queued}; {stale}"
