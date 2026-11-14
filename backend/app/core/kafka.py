"""File de messages Kafka. En cas d'échec, l'appelant (jobs.enqueue) se rabat sur le pool local."""

import json
import logging

from app.core.config import settings

log = logging.getLogger("documind.kafka")
_producer = None
SEND_TIMEOUT = 10


def _get_producer():
    global _producer
    if _producer is not None:
        return _producer
    if not settings.KAFKA_ENABLED:
        return None
    try:
        from kafka import KafkaProducer

        _producer = KafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP,
            value_serializer=lambda v: json.dumps(v).encode(),
            acks="all",
            retries=3,
            max_in_flight_requests_per_connection=1,
        )
        log.info("KafkaProducer connecté à %s", settings.KAFKA_BOOTSTRAP)
        return _producer
    except Exception as exc:
        log.warning("Kafka indisponible (%s) → pool local", exc)
        return None


def _send(topic: str, payload: dict) -> bool:
    prod = _get_producer()
    if prod is None:
        return False
    try:
        # Attente de l'accusé de réception : sans lui, un message perdu ne serait jamais traité
        prod.send(topic, payload).get(timeout=SEND_TIMEOUT)
        return True
    except Exception as exc:
        log.warning("Envoi Kafka %s impossible (%s) → pool local", topic, exc)
        return False


def enqueue_process(doc_id: int) -> bool:
    # Pas de tenant dans le message : le worker le relit en base (donnée de file non authentifiée)
    return _send("documind.process", {"doc_id": doc_id})


def enqueue_index(doc_id: int, tenant_id: int) -> bool:
    return _send("documind.index", {"doc_id": doc_id, "tenant_id": tenant_id})
