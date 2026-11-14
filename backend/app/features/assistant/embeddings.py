"""Recherche vectorielle : embeddings stockés en base. Groq n'en proposant pas, elle est désactivée sauf si un
fournisseur compatible OpenAI est configuré (EMBED_BASE_URL) ; l'assistant utilise sinon les mots-clés seuls."""

import hashlib
import logging
import math
import threading

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.assistant.models import DocumentEmbedding
from app.features.documents.models import Document

log = logging.getLogger("documind.embed")
STATES = ("a_valider", "valide", "integre")
MIN_SIM = 0.30
_running = False


def doc_text(d: Document) -> str:
    fields = "; ".join(f"{f.name}={f.value}" for f in d.fields if f.value)
    return f"{d.doc_type} {d.filename}\n{fields}\n{(d.ocr_text or '')[:1500]}"[:2200]


def enabled() -> bool:
    return settings.EMBED_ENABLED and bool(settings.EMBED_BASE_URL and settings.EMBED_MODEL)


def _embed(texts: list[str]) -> list[list[float]]:
    r = httpx.post(
        f"{settings.EMBED_BASE_URL.rstrip('/')}/embeddings",
        headers={"Authorization": f"Bearer {settings.EMBED_API_KEY}"} if settings.EMBED_API_KEY else {},
        timeout=settings.EMBED_TIMEOUT,
        json={"model": settings.EMBED_MODEL, "input": texts},
    )
    r.raise_for_status()
    out = []
    for item in sorted(r.json()["data"], key=lambda d: d["index"]):
        v = item["embedding"]
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([round(x / n, 5) for x in v])
    return out


def index_documents(db: Session, docs: list[Document]) -> int:
    if not docs:
        return 0
    tid = require_tenant()
    existing = {
        e.document_id: e
        for e in db.query(DocumentEmbedding).filter(
            DocumentEmbedding.tenant_id == tid, DocumentEmbedding.document_id.in_([d.id for d in docs])
        )
    }
    todo = []
    for d in docs:
        text = doc_text(d)
        digest = hashlib.sha256((settings.EMBED_MODEL + text).encode()).hexdigest()
        e = existing.get(d.id)
        if e and e.digest == digest and e.model == settings.EMBED_MODEL:
            continue
        todo.append((d, text, digest, e))
    for i in range(0, len(todo), 8):
        chunk = todo[i : i + 8]
        vectors = _embed([t for _, t, _, _ in chunk])
        for (d, _, digest, e), vec in zip(chunk, vectors, strict=False):
            if e:
                e.model, e.digest, e.vector, e.updated_at = settings.EMBED_MODEL, digest, vec, utcnow()
            else:
                db.add(
                    DocumentEmbedding(
                        tenant_id=tid, document_id=d.id, model=settings.EMBED_MODEL, digest=digest, vector=vec
                    )
                )
        db.commit()
    return len(todo)


def index_pending(db: Session, limit: int = 50) -> int:
    if not enabled():
        return 0
    try:
        tid = require_tenant()
    except RuntimeError:
        return 0
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .outerjoin(DocumentEmbedding, DocumentEmbedding.document_id == Document.id)
        .filter(
            Document.tenant_id == tid,
            DocumentEmbedding.document_id.is_(None),
            Document.status.in_(STATES),
            Document.ocr_text.isnot(None),
        )
        .limit(limit)
        .all()
    )
    return index_documents(db, docs)


def _reindex(tid: int) -> None:
    global _running
    try:
        with SessionLocal() as db:
            ids = [
                i
                for (i,) in db.query(Document.id)
                .filter(Document.tenant_id == tid, Document.status.in_(STATES), Document.ocr_text.isnot(None))
                .order_by(Document.id)
            ]
            for k in range(0, len(ids), 40):
                docs = (
                    db.query(Document)
                    .options(selectinload(Document.fields))
                    .filter(Document.tenant_id == tid, Document.id.in_(ids[k : k + 40]))
                    .all()
                )
                index_documents(db, docs)
    except Exception:
        log.exception("Échec de la réindexation vectorielle")
    finally:
        _running = False


def reindex_async() -> bool:
    global _running
    if _running:
        return False
    tid = require_tenant()
    _running = True
    threading.Thread(target=_reindex, args=(tid,), daemon=True, name="reindex").start()
    return True


def status(db: Session) -> dict:
    tid = require_tenant()
    eligible = (
        db.query(func.count(Document.id))
        .filter(Document.tenant_id == tid, Document.status.in_(STATES), Document.ocr_text.isnot(None))
        .scalar()
        or 0
    )
    indexed = (
        db.query(func.count(DocumentEmbedding.document_id))
        .filter(DocumentEmbedding.tenant_id == tid, DocumentEmbedding.model == settings.EMBED_MODEL)
        .scalar()
        or 0
    )
    return {
        "enabled": enabled(),
        "model": settings.EMBED_MODEL,
        "indexed": indexed,
        "eligible": eligible,
        "running": _running,
    }


def search(db: Session, question: str, k: int = 8) -> list[tuple[int, float]]:
    if not enabled():
        return []
    tid = require_tenant()
    q = _embed([question])[0]
    rows = (
        db.query(DocumentEmbedding.document_id, DocumentEmbedding.vector)
        .join(Document, Document.id == DocumentEmbedding.document_id)
        .filter(Document.tenant_id == tid, Document.status != "erreur", DocumentEmbedding.model == settings.EMBED_MODEL)
        .all()
    )
    scored = [(i, sum(a * b for a, b in zip(q, v, strict=False))) for i, v in rows if len(v) == len(q)]
    return sorted([s for s in scored if s[1] >= MIN_SIM], key=lambda s: -s[1])[:k]
