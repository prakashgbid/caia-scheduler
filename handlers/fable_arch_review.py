"""Monday anchor: queue the weekly Fable architecture-review brief."""
from handlers import fable_queue


def run() -> str:
    return fable_queue.enqueue("weekly_fable_architecture_review")
