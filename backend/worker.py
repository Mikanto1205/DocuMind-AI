"""Worker Kafka : consomme les topics documind.process et documind.index."""

import json
import logging

from kafka import KafkaConsumer

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.tenant_context import clear_tenant, set_tenant
from app.features.assistant import embeddings as embedding_service
from app.features.extraction import jobs

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("documind.worker")


def main() -> None:
    consumer = KafkaConsumer(
        "documind.process",
        "documind.index",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP,
        group_id="documind-workers",
        value_deserializer=lambda v: json.loads(v.decode()),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
        # Un document (OCR + LLM sur processeur) peut prendre plusieurs minutes : un message à la fois, et
        # jusqu'à 30 min avant que Kafka ne considère le worker comme mort (sinon : exclusion du groupe,
        # rééquilibrage et retraitement du même document par un autre worker)
        max_poll_records=1,
        max_poll_interval_ms=30 * 60 * 1000,
    )
    log.info("Worker Kafka démarré (topics: documind.process, documind.index)")
    for msg in consumer:
        doc_id = msg.value.get("doc_id")
        if msg.topic == "documind.process":
            # Même traitement que le pool local : tenant relu en base, document déjà traité ignoré
            jobs.run(doc_id)
            continue
        tenant_id = msg.value.get("tenant_id")
        if tenant_id is not None:
            set_tenant(tenant_id)
        try:
            with SessionLocal() as db:
                embedding_service.index_pending(db, 10)
        except Exception:
            log.exception("Échec du traitement %s/%s", msg.topic, doc_id)
        finally:
            clear_tenant()


if __name__ == "__main__":
    main()
