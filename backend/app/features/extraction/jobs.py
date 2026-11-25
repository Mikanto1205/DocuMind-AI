import logging
from concurrent.futures import ThreadPoolExecutor

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.tenant_context import tenant_scope
from app.features.documents.models import Document
from app.features.extraction.pipeline import process_document

log = logging.getLogger("documind.jobs")
_pool = ThreadPoolExecutor(max_workers=max(1, settings.JOB_WORKERS), thread_name_prefix="docworker")
PENDING = ("uploaded", "processing")


def _pending_tenant(doc_id: int) -> int | None:
    """Tenant du document s'il attend un traitement ; None s'il a été supprimé ou déjà traité
    (message Kafka rejoué : on ne retraite jamais un document validé)."""
    with SessionLocal() as db:
        row = db.query(Document.tenant_id, Document.status).filter(Document.id == doc_id).first()
    if row is None or row.status not in PENDING:
        return None
    return row.tenant_id


def run(doc_id: int) -> None:
    """Traite un document puis indexe les documents en attente (pool local ou worker Kafka)."""
    # Le thread n'a pas de requête HTTP : le tenant est celui du document (audit, lignes, alias, index)
    tid = _pending_tenant(doc_id)
    if tid is None:
        log.warning("Document %s introuvable ou déjà traité : job ignoré", doc_id)
        return
    with tenant_scope(tid):
        try:
            process_document(doc_id)
        except Exception:
            log.exception("Échec du job pour le document %s", doc_id)
        try:  # indexation vectorielle des nouveaux documents, si un fournisseur d'embeddings est configuré
            from app.features.assistant import embeddings as embedding_service

            if embedding_service.enabled(tid):
                with SessionLocal() as db:
                    embedding_service.index_pending(db, 5)
        except Exception as exc:
            log.info("Indexation vectorielle ignorée : %s", exc)


def enqueue(doc_id: int) -> None:
    # Kafka (worker.py) si activé et joignable, sinon pool local
    if settings.KAFKA_ENABLED:
        from app.core import kafka as kafka_service

        if kafka_service.enqueue_process(doc_id):
            return
    _pool.submit(run, doc_id)


def recover() -> int:
    with SessionLocal() as db:
        ids = [d.id for d in db.query(Document).filter(Document.status.in_(PENDING)).order_by(Document.id)]
    for i in ids:
        enqueue(i)
    return len(ids)


def shutdown() -> None:
    _pool.shutdown(wait=False, cancel_futures=True)
