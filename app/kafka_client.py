"""Best-effort Kafka publisher for job-execution events. Never blocks/raises
into the caller -- a Kafka outage must not fail a scheduled job."""
import json
import logging

from app import config

logger = logging.getLogger("caia-scheduler.kafka")

try:
    from confluent_kafka import Producer
except Exception:  # pragma: no cover - import guard only
    Producer = None

_producer = None


def _get_producer():
    global _producer
    if Producer is None:
        return None
    if _producer is None:
        try:
            _producer = Producer({"bootstrap.servers": config.KAFKA_BOOTSTRAP})
        except Exception as exc:  # pragma: no cover
            logger.warning("kafka producer init failed: %s", exc)
            _producer = None
    return _producer


def publish_execution(event: dict) -> None:
    producer = _get_producer()
    if producer is None:
        return
    try:
        producer.produce(config.KAFKA_TOPIC_EXECUTIONS, json.dumps(event).encode("utf-8"))
        producer.poll(0)
    except Exception as exc:  # pragma: no cover
        logger.warning("kafka publish failed for %s: %s", event.get("job_name"), exc)
