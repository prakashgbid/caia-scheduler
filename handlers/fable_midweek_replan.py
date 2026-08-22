"""Wednesday anchor: queue the mid-week Fable re-plan brief."""
from handlers import fable_queue


def run() -> str:
    return fable_queue.enqueue("weekly_fable_midweek_replan")
