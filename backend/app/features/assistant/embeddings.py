"""Recherche vectorielle de l'assistant : fragments de documents transformés en vecteurs (embeddings).

Les embeddings servent à RETROUVER les passages pertinents ; Groq, distinct, génère les réponses (RAG,
assistant/service). Groq ne fournissant pas d'embeddings, un fournisseur compatible OpenAI (POST /embeddings)
est configuré à part : par organisation (table embedding_configs, clé API chiffrée), sinon par .env (EMBED_*).

- Fragments : la fiche du document (type, nom, champs validés) puis son texte OCR découpé en passages qui se
  chevauchent. Réindexer remplace les fragments du couple (document, modèle) en une transaction : sans doublon.
- Changement de modèle : les fragments de l'ancien modèle restent jusqu'au nettoyage explicite ; la recherche
  n'utilise que le modèle actif (les dimensions de deux modèles ne se comparent pas).
- Confidentialité : vers un fournisseur EXTERNE, un document que la garde Groq garde en local (CV, mention
  sensible : llm_guard.blocked_reason) n'est pas envoyé ; il est compté « exclu ». Un fournisseur local
  (Ollama sur cette machine) peut tout indexer.
- Index : tâches en arrière-plan (fil d'exécution, comme la réindexation existante), suivies en base.
"""

import dataclasses
import datetime as dt
import hashlib
import ipaddress
import logging
import math
import threading
from urllib.parse import urlsplit

import httpx
import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.orm import utcnow
from app.core.tenant_context import get_tenant, require_tenant, tenant_scope
from app.features.assistant.models import (
    DocumentChunk,
    DocumentEmbedding,
    DocumentIndexState,
    EmbeddingConfig,
    VectorIndexRun,
    VectorSearchFeedback,
)
from app.features.documents.models import Document

log = logging.getLogger("documind.embed")
STATES = ("a_valider", "valide", "integre")
MIN_SIM = 0.30
CHUNK_SIZE = 900
CHUNK_OVERLAP = 150
MAX_CHUNKS = 30
BATCH = 16
STALE_RUN = dt.timedelta(hours=2)

PROVIDERS: dict[str, dict] = {
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "models": {"text-embedding-3-small": 1536, "text-embedding-3-large": 3072, "text-embedding-ada-002": 1536},
        "needs_key": True,
    },
    "mistral": {
        "label": "Mistral AI",
        "base_url": "https://api.mistral.ai/v1",
        "models": {"mistral-embed": 1024},
        "needs_key": True,
    },
    "ollama": {
        "label": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "models": {"nomic-embed-text": 768, "mxbai-embed-large": 1024, "all-minilm": 384},
        "needs_key": False,
    },
    "compatible": {"label": "Serveur compatible OpenAI", "base_url": "", "models": {}, "needs_key": False},
}

_locks: dict[int, threading.Lock] = {}


class EmbedError(RuntimeError):
    """Erreur compréhensible pour l'utilisateur ; ne contient jamais la clé API."""


@dataclasses.dataclass
class Cfg:
    provider: str
    base_url: str
    model: str
    api_key: str
    source: str  # organisation | serveur
    dimension: int | None = None


# ------------------------------------------------------------------ configuration


def _decrypt(value: str | None) -> str:
    if not value:
        return ""
    from app.core.storage import decrypt

    return decrypt(value.encode()).decode()


def encrypt_key(value: str) -> str:
    from app.core.storage import encrypt

    return encrypt(value.encode()).decode()


def _env_cfg() -> Cfg | None:
    if not (settings.EMBED_ENABLED and settings.EMBED_BASE_URL and settings.EMBED_MODEL):
        return None
    return Cfg("compatible", settings.EMBED_BASE_URL, settings.EMBED_MODEL, settings.EMBED_API_KEY, "serveur")


def config_row(db: Session, tid: int) -> EmbeddingConfig | None:
    return db.query(EmbeddingConfig).filter(EmbeddingConfig.tenant_id == tid).first()


def get_config(db: Session, tid: int) -> Cfg | None:
    """Configuration active : celle de l'organisation si elle est activée, sinon celle du serveur (.env)."""
    row = config_row(db, tid)
    if row and row.enabled:
        return Cfg(row.provider, row.base_url, row.model, _decrypt(row.api_key_enc), "organisation", row.dimension)
    return _env_cfg()


def enabled(tid: int | None = None) -> bool:
    tid = tid if tid is not None else get_tenant()
    if tid is None:
        return _env_cfg() is not None
    with SessionLocal() as db:
        return get_config(db, tid) is not None


def allow_local() -> bool:
    return settings.EMBED_ALLOW_LOCAL if settings.EMBED_ALLOW_LOCAL is not None else not settings.is_production


def is_local(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_url(url: str) -> str:
    """Adresse du fournisseur : boucle locale autorisée pour un serveur local (hors production par défaut),
    sinon garde SSRF commune (réseaux internes et métadonnées refusés)."""
    from app.core.outbound import UnsafeUrl
    from app.core.outbound import check_url as outbound_check

    url = (url or "").strip().rstrip("/")
    if is_local(url):
        if not allow_local():
            raise EmbedError("Fournisseur local refusé (EMBED_ALLOW_LOCAL désactivé en production).")
        if urlsplit(url).scheme not in ("http", "https"):
            raise EmbedError("L'adresse doit commencer par http:// ou https://")
        return url
    try:
        return outbound_check(url)
    except UnsafeUrl as exc:
        raise EmbedError(str(exc)) from exc


# ------------------------------------------------------------------ appel au fournisseur


def _embed(texts: list[str], cfg: Cfg | None = None) -> list[list[float]]:
    """Vecteurs normalisés (norme 1 : le produit scalaire est la similarité cosinus)."""
    cfg = (
        cfg
        or _env_cfg()
        or Cfg("compatible", settings.EMBED_BASE_URL, settings.EMBED_MODEL, settings.EMBED_API_KEY, "serveur")
    )
    try:
        r = httpx.post(
            f"{cfg.base_url.rstrip('/')}/embeddings",
            headers={"Authorization": f"Bearer {cfg.api_key}"} if cfg.api_key else {},
            timeout=settings.EMBED_TIMEOUT,
            json={"model": cfg.model, "input": texts},
        )
    except httpx.TimeoutException as exc:
        raise EmbedError(f"Le fournisseur ne répond pas (délai de {settings.EMBED_TIMEOUT} s dépassé).") from exc
    except httpx.HTTPError as exc:
        raise EmbedError(f"Fournisseur injoignable ({exc.__class__.__name__}) : vérifiez l'adresse.") from exc
    if r.status_code in (401, 403):
        raise EmbedError("Clé API refusée par le fournisseur.")
    if r.status_code == 404:
        raise EmbedError(f"Modèle « {cfg.model} » ou service /embeddings introuvable chez ce fournisseur.")
    if r.status_code == 429:
        raise EmbedError("Quota du fournisseur atteint : réessayez plus tard.")
    if r.status_code >= 400:
        raise EmbedError(f"Le fournisseur a refusé la demande (HTTP {r.status_code}).")
    try:
        items = sorted(r.json()["data"], key=lambda d: d["index"])
    except (ValueError, KeyError, TypeError) as exc:
        raise EmbedError("Réponse du fournisseur illisible : ce n'est pas un service /embeddings compatible.") from exc
    out = []
    for item in items:
        v = item["embedding"]
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        out.append([round(x / n, 6) for x in v])
    return out


def test_connection(cfg: Cfg) -> dict:
    """Vrai appel au fournisseur : renvoie la dimension réelle des vecteurs, ou l'erreur."""
    started = dt.datetime.now(dt.UTC)
    try:
        check_url(cfg.base_url)
        vec = _embed(["Test de connexion DocuMind AI : facture, contrat, bon de livraison."], cfg)
    except EmbedError as exc:
        return {"ok": False, "error": str(exc), "dimension": None}
    ms = round((dt.datetime.now(dt.UTC) - started).total_seconds() * 1000)
    return {"ok": True, "error": None, "dimension": len(vec[0]), "latency_ms": ms}


# ------------------------------------------------------------------ documents et fragments


def doc_text(d: Document) -> str:
    """Conservé pour compatibilité : texte résumé d'un document."""
    fields = "; ".join(f"{f.name}={f.value}" for f in d.fields if f.value)
    return f"{d.doc_type} {d.filename}\n{fields}\n{(d.ocr_text or '')[:1500]}"[:2200]


def _normalized(text: str) -> tuple[str, list[int]]:
    """Texte aux espaces normalisés (comme le découpage historique) et position d'origine de chaque caractère."""
    out: list[str] = []
    origin: list[int] = []
    prev_space = False
    for i, ch in enumerate(text):
        if ch in (" ", "\t"):
            if prev_space:
                continue
            ch, prev_space = " ", True
        else:
            prev_space = False
        out.append(ch)
        origin.append(i)
    norm = "".join(out)
    lead = len(norm) - len(norm.lstrip())
    norm = norm.strip()
    return norm, origin[lead : lead + len(norm)]


def chunk_spans(d: Document) -> list[tuple[str, int | None, int | None]]:
    """Fragments (texte, position dans ocr_text, page) : fiche du document (sans page) puis passages du texte,
    découpés aux fins de paragraphe ou de phrase, qui se chevauchent."""
    from app.features.extraction.pipeline import page_of

    label = d.doc_type_label or d.doc_type
    head = f"« {d.filename} » ({label})"
    # Ordre stable (la relation n'est pas triée) : sinon l'empreinte varierait d'un chargement à l'autre.
    ordered = sorted(d.fields, key=lambda f: (getattr(f, "id", None) or 0, f.name))
    fields = "\n".join(f"{f.name} : {f.value}" for f in ordered if (f.value or "").strip())
    out: list[tuple[str, int | None, int | None]] = [(f"Document {head}\n{fields}"[:1500], None, None)]
    text, origin = _normalized(d.ocr_text or "")
    starts = getattr(d, "page_starts", None)
    single = _single_page(d)
    pos = 0
    while pos < len(text) and len(out) < MAX_CHUNKS:
        end = min(len(text), pos + CHUNK_SIZE)
        if end < len(text):
            cut = max(text.rfind("\n", pos + CHUNK_SIZE // 2, end), text.rfind(". ", pos + CHUNK_SIZE // 2, end))
            end = cut + 1 if cut > 0 else end
        raw = text[pos:end]
        piece = raw.strip()
        if piece:
            first = pos + (len(raw) - len(raw.lstrip()))
            offset = origin[first] if first < len(origin) else None
            page = page_of(starts, offset) if starts else (1 if single else None)
            out.append((f"{head} : {piece}", offset, page))
        if end >= len(text):
            break
        pos = max(end - CHUNK_OVERLAP, pos + 1)
    return out


def _single_page(d: Document) -> bool:
    """Sans repère enregistré : une image (hors TIFF, qui peut compter plusieurs pages) n'a qu'une page."""
    mime = getattr(d, "mime_type", "") or ""
    return mime.startswith("image/") and "tif" not in mime


def chunks_of(d: Document) -> list[str]:
    """Textes des fragments (empreinte et vecteurs) : inchangés par l'ajout des repères de page."""
    return [t for t, _, _ in chunk_spans(d)]


def digest_of(texts: list[str], model: str) -> str:
    return hashlib.sha256((model + "\x00" + "\x01".join(texts)).encode()).hexdigest()


def exclusion_reason(d: Document, cfg: Cfg) -> str | None:
    """Motif d'exclusion de l'index ; None si le document peut être indexé avec ce fournisseur."""
    if is_local(cfg.base_url):
        return None
    from app.features.extraction.llm_guard import blocked_reason

    reason = blocked_reason(d.ocr_text or "", d.doc_type)
    return f"Gardé en local (confidentialité) : {reason}" if reason else None


def _eligible_query(db: Session, tid: int):
    return db.query(Document).filter(
        Document.tenant_id == tid, Document.status.in_(STATES), Document.ocr_text.isnot(None), Document.ocr_text != ""
    )


def _index_document(db: Session, d: Document, cfg: Cfg) -> int:
    """Remplace les fragments (document, modèle) ; renvoie le nombre de fragments."""
    spans = chunk_spans(d)
    texts = [t for t, _, _ in spans]
    vectors: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        vectors += _embed(texts[i : i + BATCH], cfg)
    if not vectors:
        return 0
    digest = digest_of(texts, cfg.model)
    db.query(DocumentChunk).filter(DocumentChunk.document_id == d.id, DocumentChunk.model == cfg.model).delete(
        synchronize_session=False
    )
    db.add_all(
        DocumentChunk(
            tenant_id=d.tenant_id,
            document_id=d.id,
            chunk_index=i,
            text=t,
            model=cfg.model,
            dimension=len(v),
            digest=digest,
            vector=v,
            page=spans[i][2],
            start_offset=spans[i][1],
        )
        for i, (t, v) in enumerate(zip(texts, vectors, strict=True))
    )
    db.commit()
    return len(texts)


def _set_state(db: Session, d: Document, status: str, model: str | None, error: str | None = None) -> None:
    st = db.get(DocumentIndexState, d.id)
    if st is None:
        st = DocumentIndexState(document_id=d.id, tenant_id=d.tenant_id, attempts=0)
        db.add(st)
    if status == "echec":
        st.attempts = (st.attempts or 0) + 1
    elif status == "indexe":
        st.attempts = 0
    st.status, st.model, st.error, st.updated_at = status, model, (error or None) and error[:500], utcnow()


def index_document(db: Session, d: Document, cfg: Cfg) -> int:
    """Remplace les fragments (document, modèle) ; renvoie le nombre de fragments. État d'indexation tenu à jour :
    « en_cours », puis « indexe » ou « echec » (l'erreur est conservée et l'exception relancée)."""
    _set_state(db, d, "en_cours", cfg.model)
    db.commit()
    try:
        n = _index_document(db, d, cfg)
    except Exception as exc:
        db.rollback()
        message = str(exc) if isinstance(exc, EmbedError) else f"Erreur inattendue ({exc.__class__.__name__})"
        _set_state(db, d, "echec", cfg.model, message)
        db.commit()
        raise
    _set_state(db, d, "indexe", cfg.model)
    db.commit()
    return n


MAX_ATTEMPTS = 3
RETRY_MINUTES = 10  # délai avant nouvelle tentative automatique, multiplié par le nombre d'échecs


def _retry_due(st: DocumentIndexState | None) -> bool:
    if st is None or st.status != "echec":
        return True
    if (st.attempts or 0) >= MAX_ATTEMPTS:
        return False
    return utcnow() - st.updated_at >= dt.timedelta(minutes=RETRY_MINUTES * (st.attempts or 1))


def _provider_down(message: str) -> bool:
    return any(k in message for k in ("injoignable", "Délai", "Quota", "Clé API", "HTTP 5"))


def index_states(db: Session, tid: int) -> dict:
    """État d'indexation des documents éligibles : en attente (jamais indexés ou modifiés depuis), en cours,
    indexés à jour, en échec (avec l'erreur et le nombre de tentatives)."""
    cfg = get_config(db, tid)
    docs = _eligible_query(db, tid).options(selectinload(Document.fields)).all()
    states = {s.document_id: s for s in db.query(DocumentIndexState).filter(DocumentIndexState.tenant_id == tid)}
    digests = _indexed_digests(db, tid, cfg.model) if cfg else {}
    counts = {"en_attente": 0, "en_cours": 0, "indexe": 0, "echec": 0, "exclu": 0}
    failed = []
    for d in docs:
        st = states.get(d.id)
        if cfg and exclusion_reason(d, cfg):
            counts["exclu"] += 1
        elif st and st.status == "en_cours":
            counts["en_cours"] += 1
        elif cfg and digests.get(d.id) == digest_of(chunks_of(d), cfg.model):
            counts["indexe"] += 1
        elif st and st.status == "echec":
            counts["echec"] += 1
            failed.append({"document": str(d.uuid), "filename": d.filename, "error": st.error,
                           "attempts": st.attempts, "retry": _retry_due(st)})  # fmt: skip
        else:
            counts["en_attente"] += 1
    return {"counts": counts, "failed": failed}


def is_indexed(db: Session, d: Document) -> bool:
    """Le document a-t-il des fragments à jour pour le modèle actif ?"""
    cfg = get_config(db, d.tenant_id)
    if cfg is None:
        return False
    digests = _indexed_digests(db, d.tenant_id, cfg.model)
    return digests.get(d.id) == digest_of(chunks_of(d), cfg.model)


def index_soon(tid: int, doc_ids: list[int]) -> None:
    """Réindexation en arrière-plan de documents modifiés (correction, validation), sans bloquer la requête."""

    def work() -> None:
        lock = _locks.setdefault(tid, threading.Lock())
        with lock, tenant_scope(tid), SessionLocal() as db:
            cfg = get_config(db, tid)
            if cfg is None:
                return
            for d in db.query(Document).options(selectinload(Document.fields)).filter(Document.id.in_(doc_ids)):
                if d.status in STATES and (d.ocr_text or "").strip() and exclusion_reason(d, cfg) is None:
                    try:
                        index_document(db, d, cfg)
                    except Exception as exc:  # noqa: BLE001 - état « echec » déjà enregistré, nouvelle tentative plus tard
                        log.info("Indexation de %s reportée : %s", d.id, exc)

    threading.Thread(target=work, daemon=True, name="vector-index-doc").start()


def _indexed_digests(db: Session, tid: int, model: str) -> dict[int, str]:
    return dict(
        db.query(DocumentChunk.document_id, func.min(DocumentChunk.digest))
        .filter(DocumentChunk.tenant_id == tid, DocumentChunk.model == model)
        .group_by(DocumentChunk.document_id)
        .all()
    )


# ------------------------------------------------------------------ opérations en arrière-plan


def running_run(db: Session, tid: int) -> VectorIndexRun | None:
    run = (
        db.query(VectorIndexRun)
        .filter(VectorIndexRun.tenant_id == tid, VectorIndexRun.status == "running")
        .order_by(VectorIndexRun.id.desc())
        .first()
    )
    if run and utcnow() - run.started_at > STALE_RUN:  # interrompue (redémarrage) : close pour ne pas bloquer
        run.status, run.finished_at = "error", utcnow()
        run.errors = [*(run.errors or []), {"document": None, "filename": None, "error": "Opération interrompue"}]
        db.commit()
        return None
    return run


def _run_index(tid: int, run_id: int, doc_ids: list[int], cfg: Cfg) -> None:
    lock = _locks.setdefault(tid, threading.Lock())
    with lock, tenant_scope(tid), SessionLocal() as db:
        run = db.get(VectorIndexRun, run_id)
        errors: list[dict] = []
        try:
            for doc_id in doc_ids:
                d = db.query(Document).options(selectinload(Document.fields)).filter(Document.id == doc_id).first()
                if d is None:
                    continue
                try:
                    run.chunks += index_document(db, d, cfg)
                    run.ok += 1
                except Exception as exc:  # une erreur de document n'arrête pas l'indexation des autres
                    db.rollback()
                    run = db.get(VectorIndexRun, run_id)
                    run.failed += 1
                    message = (
                        str(exc) if isinstance(exc, EmbedError) else f"Erreur inattendue ({exc.__class__.__name__})"
                    )
                    errors.append({"document": str(d.uuid), "filename": d.filename, "error": message[:300]})
                    run.errors = errors[-200:]
                run.done += 1
                db.commit()
            run.status = "done"
        except Exception:
            log.exception("Échec de l'indexation vectorielle")
            db.rollback()
            run = db.get(VectorIndexRun, run_id)
            run.status = "error"
        run.finished_at = utcnow()
        db.commit()


def start_index(db: Session, user_id: int | None, scope: str, document_uuids: list | None = None) -> VectorIndexRun:
    """Lance une indexation en arrière-plan. scope : « a_faire » (manquants et périmés), « tout », « selection »."""
    tid = require_tenant()
    cfg = get_config(db, tid)
    if cfg is None:
        raise EmbedError("Aucun fournisseur d'embeddings configuré.")
    if running_run(db, tid):
        raise EmbedError("Une opération d'indexation est déjà en cours.")
    q = _eligible_query(db, tid).options(selectinload(Document.fields))
    if scope == "selection":
        q = q.filter(Document.uuid.in_(document_uuids or []))
    docs = [d for d in q.order_by(Document.id).all() if exclusion_reason(d, cfg) is None]
    if scope == "a_faire":
        indexed = _indexed_digests(db, tid, cfg.model)
        docs = [d for d in docs if indexed.get(d.id) != digest_of(chunks_of(d), cfg.model)]
    run = VectorIndexRun(
        tenant_id=tid, kind="indexation", model=cfg.model, total=len(docs), started_by=user_id, errors=[]
    )
    db.add(run)
    db.commit()
    if docs:
        threading.Thread(
            target=_run_index, args=(tid, run.id, [d.id for d in docs], cfg), daemon=True, name="vector-index"
        ).start()
    else:
        run.status, run.finished_at = "done", utcnow()
        db.commit()
    return run


def index_pending(db: Session, limit: int = 50) -> int:
    """Après un traitement de document (arrière-plan) : indexe les documents absents de l'index ou modifiés
    depuis, et retente les échecs dont le délai est écoulé (3 tentatives au plus). Fournisseur injoignable :
    arrêt immédiat, les autres documents restent « en attente »."""
    tid = get_tenant()
    if tid is None:
        return 0
    cfg = get_config(db, tid)
    if cfg is None or running_run(db, tid):
        return 0
    indexed = _indexed_digests(db, tid, cfg.model)
    states = {s.document_id: s for s in db.query(DocumentIndexState).filter(DocumentIndexState.tenant_id == tid)}
    n = 0
    for d in _eligible_query(db, tid).options(selectinload(Document.fields)).order_by(Document.id.desc()).limit(200):
        if n >= limit:
            break
        if exclusion_reason(d, cfg) is not None or indexed.get(d.id) == digest_of(chunks_of(d), cfg.model):
            continue
        if not _retry_due(states.get(d.id)):
            continue
        try:
            index_document(db, d, cfg)
        except EmbedError as exc:
            if _provider_down(str(exc)):
                log.warning("Indexation suspendue : %s", exc)
                break
        except Exception:  # noqa: BLE001 - échec enregistré dans l'état du document
            log.exception("Indexation du document %s en échec", d.id)
        n += 1
    return n


def reindex_async() -> bool:
    """Compatibilité : indexation des documents manquants ou périmés."""
    with SessionLocal() as db:
        try:
            start_index(db, None, "a_faire")
            return True
        except EmbedError:
            return False


# ------------------------------------------------------------------ état, synchronisation, nettoyage


def _run_out(r: VectorIndexRun) -> dict:
    return {
        "id": r.id,
        "kind": r.kind,
        "model": r.model,
        "status": r.status,
        "total": r.total,
        "done": r.done,
        "ok": r.ok,
        "failed": r.failed,
        "chunks": r.chunks,
        "errors": r.errors or [],
        "started_at": r.started_at.isoformat(),
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
    }


def sync_report(db: Session) -> dict:
    """Compare documents éligibles et index : manquants, modifiés depuis l'indexation, exclus, orphelins."""
    tid = require_tenant()
    cfg = get_config(db, tid)
    docs = _eligible_query(db, tid).options(selectinload(Document.fields)).order_by(Document.id).all()
    model = cfg.model if cfg else None
    indexed = _indexed_digests(db, tid, model) if model else {}
    missing, outdated, excluded, current = [], [], [], []
    for d in docs:
        item = {"id": str(d.uuid), "filename": d.filename, "doc_type": d.doc_type, "doc_type_label": d.doc_type_label}
        reason = exclusion_reason(d, cfg) if cfg else None
        if reason:
            excluded.append({**item, "reason": reason})
        elif d.id not in indexed:
            missing.append(item)
        elif indexed[d.id] != digest_of(chunks_of(d), model):
            outdated.append(item)
        else:
            current.append(item)
    eligible_ids = {d.id for d in docs if not (cfg and exclusion_reason(d, cfg))}
    orphan_rows = (
        db.query(DocumentChunk.document_id, Document.filename, Document.status, func.count(DocumentChunk.id))
        .join(Document, Document.id == DocumentChunk.document_id)
        .filter(DocumentChunk.tenant_id == tid, DocumentChunk.model == (model or ""))
        .group_by(DocumentChunk.document_id, Document.filename, Document.status)
        .all()
    )
    orphans = [{"filename": f, "status": s, "chunks": n} for i, f, s, n in orphan_rows if i not in eligible_ids]
    other_models = [
        {"model": m, "chunks": n, "documents": nd}
        for m, n, nd in db.query(
            DocumentChunk.model, func.count(DocumentChunk.id), func.count(func.distinct(DocumentChunk.document_id))
        )
        .filter(DocumentChunk.tenant_id == tid, DocumentChunk.model != (model or ""))
        .group_by(DocumentChunk.model)
    ]
    legacy = db.query(func.count(DocumentEmbedding.document_id)).filter(DocumentEmbedding.tenant_id == tid).scalar()
    report = {
        "model": model,
        "eligible": len(docs),
        "up_to_date": len(current),
        "current": current,
        "missing": missing,
        "outdated": outdated,
        "excluded": excluded,
        "orphans": orphans,
        "other_models": other_models,
        "legacy": legacy or 0,
        "checked_at": utcnow().isoformat(),
    }
    return report


def record_sync(db: Session, user_id: int | None, report: dict) -> None:
    db.add(
        VectorIndexRun(
            tenant_id=require_tenant(),
            kind="synchronisation",
            model=report["model"],
            status="done",
            total=report["eligible"],
            ok=report["up_to_date"],
            failed=len(report["missing"]) + len(report["outdated"]),
            started_by=user_id,
            finished_at=utcnow(),
            errors=[],
        )
    )
    db.commit()


def clean_preview(db: Session) -> dict:
    """Entrées vectorielles inutiles : fragments orphelins (document plus éligible), anciens modèles, ancien index
    (un vecteur par document, avant les fragments). Les documents eux-mêmes ne sont jamais concernés."""
    rep = sync_report(db)
    return {
        "orphans": rep["orphans"],
        "other_models": rep["other_models"],
        "legacy": rep["legacy"],
        "total_rows": sum(o["chunks"] for o in rep["orphans"])
        + sum(m["chunks"] for m in rep["other_models"])
        + rep["legacy"],
    }


def clean(db: Session, user_id: int | None, orphans: bool, other_models: bool, legacy: bool) -> dict:
    tid = require_tenant()
    cfg = get_config(db, tid)
    deleted = {"orphans": 0, "other_models": 0, "legacy": 0}
    if orphans and cfg:
        eligible = {
            d.id
            for d in _eligible_query(db, tid).options(selectinload(Document.fields))
            if exclusion_reason(d, cfg) is None
        }
        q = db.query(DocumentChunk).filter(DocumentChunk.tenant_id == tid, DocumentChunk.model == cfg.model)
        if eligible:
            q = q.filter(DocumentChunk.document_id.notin_(eligible))
        deleted["orphans"] = q.delete(synchronize_session=False)
    if other_models:
        q = db.query(DocumentChunk).filter(DocumentChunk.tenant_id == tid)
        if cfg:
            q = q.filter(DocumentChunk.model != cfg.model)
        deleted["other_models"] = q.delete(synchronize_session=False)
    if legacy:
        deleted["legacy"] = (
            db.query(DocumentEmbedding).filter(DocumentEmbedding.tenant_id == tid).delete(synchronize_session=False)
        )
    db.add(
        VectorIndexRun(
            tenant_id=tid,
            kind="nettoyage",
            model=cfg.model if cfg else None,
            status="done",
            total=sum(deleted.values()),
            ok=sum(deleted.values()),
            started_by=user_id,
            finished_at=utcnow(),
            errors=[],
        )
    )
    db.commit()
    return deleted


def status(db: Session) -> dict:
    tid = require_tenant()
    row = config_row(db, tid)
    cfg = get_config(db, tid)
    run = running_run(db, tid)
    model = cfg.model if cfg else None
    docs = _eligible_query(db, tid).options(selectinload(Document.fields)).all()
    excluded = sum(1 for d in docs if cfg and exclusion_reason(d, cfg))
    indexable = len(docs) - excluded
    digests = _indexed_digests(db, tid, model) if model else {}
    # « Indexé » = présent dans l'index ET à jour (même contenu qu'à l'indexation) ; sinon « périmé ».
    indexable_docs = [d for d in docs if d.id in digests and not exclusion_reason(d, cfg)]
    indexed_ids = {d.id for d in indexable_docs if digests[d.id] == digest_of(chunks_of(d), model)}
    outdated = len(indexable_docs) - len(indexed_ids)
    indexed = len(indexed_ids)
    chunk_q = db.query(DocumentChunk).filter(DocumentChunk.tenant_id == tid, DocumentChunk.model == (model or ""))
    chunks = chunk_q.count() if model else 0
    last_indexed = chunk_q.with_entities(func.max(DocumentChunk.created_at)).scalar() if model else None
    runs = db.query(VectorIndexRun).filter(VectorIndexRun.tenant_id == tid).order_by(VectorIndexRun.id.desc()).limit(10)
    runs = [_run_out(r) for r in runs]
    last_index = next((r for r in runs if r["kind"] == "indexation" and r["status"] != "running"), None)
    failed_docs = [e for e in (last_index or {}).get("errors", []) if e.get("document")]
    last_sync = next((r["finished_at"] for r in runs if r["kind"] == "synchronisation"), None)
    tested_ok = row.last_test_ok if row else None
    if cfg is None:
        state = "desactive"
    elif run:
        state = "indexation"
    elif cfg.source == "organisation" and tested_ok is False:
        state = "erreur"
    elif cfg.source == "organisation" and not tested_ok:
        state = "configuration"
    else:
        state = "operationnel"
    by_type: dict[str, list[int]] = {}
    for d in docs:
        t = by_type.setdefault(d.doc_type, [0, 0])
        t[0] += 1
        t[1] += d.id in indexed_ids
    feedback = dict(
        db.query(VectorSearchFeedback.rating, func.count(VectorSearchFeedback.id))
        .filter(VectorSearchFeedback.tenant_id == tid, VectorSearchFeedback.model == (model or ""))
        .group_by(VectorSearchFeedback.rating)
        .all()
    )
    return {
        "state": state,
        "checked_at": utcnow().isoformat(),
        "enabled": cfg is not None,
        "config": None
        if cfg is None
        else {
            "provider": cfg.provider,
            "provider_label": PROVIDERS.get(cfg.provider, {}).get("label", cfg.provider),
            "base_url": cfg.base_url,
            "model": cfg.model,
            "source": cfg.source,
            "local": is_local(cfg.base_url),
            "dimension": (row.dimension if row and cfg.source == "organisation" else None)
            or db.query(func.max(DocumentChunk.dimension))
            .filter(DocumentChunk.tenant_id == tid, DocumentChunk.model == cfg.model)
            .scalar(),
            "has_api_key": bool(cfg.api_key),
            "last_test_at": row.last_test_at.isoformat() if row and row.last_test_at else None,
            "last_test_ok": tested_ok,
            "last_test_error": row.last_test_error if row else None,
        },
        "counts": {
            "eligible": len(docs),
            "indexable": indexable,
            "excluded": excluded,
            "indexed": indexed,
            "pending": max(0, indexable - indexed - len(failed_docs)),
            "outdated": outdated,
            "failed": len(failed_docs),
            "chunks": chunks,
            "coverage": round(100 * indexed / indexable, 1) if indexable else None,
        },
        "by_type": [{"doc_type": t, "eligible": n, "indexed": i} for t, (n, i) in sorted(by_type.items())],
        "last_indexed_at": last_indexed.isoformat() if last_indexed else None,
        "last_sync_at": last_sync,
        "running": _run_out(run) if run else None,
        "runs": runs,
        "failed_documents": failed_docs,
        "feedback": {k: feedback.get(k, 0) for k in ("pertinent", "partiel", "non")},
        "index_states": index_states(db, tid),
        # compatibilité avec l'ancien écran
        "model": model or "",
        "eligible": indexable,
    }


# ------------------------------------------------------------------ recherche


def _matrix(db: Session, tid: int, model: str, dim: int):
    rows = (
        db.query(DocumentChunk.id, DocumentChunk.document_id, DocumentChunk.chunk_index, DocumentChunk.vector)
        .join(Document, Document.id == DocumentChunk.document_id)
        .filter(
            DocumentChunk.tenant_id == tid,
            Document.tenant_id == tid,
            DocumentChunk.model == model,
            DocumentChunk.dimension == dim,
            Document.status.in_(STATES),
        )
        .all()
    )
    if not rows:
        return rows, None
    return rows, np.asarray([r.vector for r in rows], dtype=np.float32)


def search_passages(db: Session, question: str, k: int = 8) -> list[dict]:
    """Passages les plus proches de la question (similarité cosinus), documents du tenant seulement."""
    tid = require_tenant()
    cfg = get_config(db, tid)
    if cfg is None:
        raise EmbedError("Recherche vectorielle désactivée : aucun fournisseur d'embeddings configuré.")
    q = np.asarray(_embed([question], cfg)[0], dtype=np.float32)
    rows, mat = _matrix(db, tid, cfg.model, len(q))
    if mat is None:
        return []
    scores = mat @ q
    order = np.argsort(-scores)[: k * 3]
    picked = [(rows[i], float(scores[i])) for i in order][:k]
    texts = dict(db.query(DocumentChunk.id, DocumentChunk.text).filter(DocumentChunk.id.in_([r.id for r, _ in picked])))
    docs = {d.id: d for d in db.query(Document).filter(Document.id.in_({r.document_id for r, _ in picked}))}
    return [
        {
            "document": {
                "id": str(docs[r.document_id].uuid),
                "filename": docs[r.document_id].filename,
                "doc_type": docs[r.document_id].doc_type,
                "doc_type_label": docs[r.document_id].doc_type_label,
                "status": docs[r.document_id].status,
            },
            "chunk_index": r.chunk_index,
            "kind": "fiche" if r.chunk_index == 0 else "passage",
            "excerpt": texts.get(r.id, "")[:600],
            "score": round(s, 4),
            "above_threshold": s >= MIN_SIM,
        }
        for r, s in picked
    ]


def search(db: Session, question: str, k: int = 8) -> list[tuple[int, float]]:
    """Pour l'assistant (RAG hybride) : meilleur score par document, au-dessus du seuil ; [] si désactivée."""
    tid = get_tenant()
    if tid is None or db is None:
        return []
    cfg = get_config(db, tid)
    if cfg is None:
        return []
    q = np.asarray(_embed([question], cfg)[0], dtype=np.float32)
    rows, mat = _matrix(db, tid, cfg.model, len(q))
    if mat is None:
        return []
    best: dict[int, float] = {}
    for r, s in zip(rows, (mat @ q).tolist(), strict=True):
        if s >= MIN_SIM and s > best.get(r.document_id, -1):
            best[r.document_id] = s
    return sorted(best.items(), key=lambda x: -x[1])[:k]


def retry_failed(db: Session, user_id: int | None) -> VectorIndexRun:
    """Nouvelle tentative pour les documents en échec : compteur remis à zéro, indexation en arrière-plan."""
    tid = require_tenant()
    failed = db.query(DocumentIndexState).filter(
        DocumentIndexState.tenant_id == tid, DocumentIndexState.status == "echec"
    )
    ids = [s.document_id for s in failed]
    if not ids:
        raise EmbedError("Aucun document en échec d'indexation.")
    for s in failed:
        s.attempts = 0
    db.commit()
    uuids = [u for (u,) in db.query(Document.uuid).filter(Document.id.in_(ids))]
    return start_index(db, user_id, "selection", uuids)


def vector_passages(db: Session, question: str, k: int = 10, doc_ids: set[int] | None = None) -> list[dict]:
    """Passages les plus proches de la question (assistant) : document, fragment, page, position, score.
    Lève EmbedError si aucun fournisseur n'est configuré ou s'il ne répond pas : jamais de repli silencieux."""
    tid = require_tenant()
    cfg = get_config(db, tid)
    if cfg is None:
        raise EmbedError("Recherche vectorielle indisponible : aucun fournisseur d'embeddings configuré.")
    q = np.asarray(_embed([question], cfg)[0], dtype=np.float32)
    rows, mat = _matrix(db, tid, cfg.model, len(q))
    if mat is None:
        return []
    scores = mat @ q
    order = [i for i in np.argsort(-scores) if doc_ids is None or rows[i].document_id in doc_ids][: k * 2]
    picked = [(rows[i], float(scores[i])) for i in order if scores[i] >= MIN_SIM][:k]
    meta = {
        c.id: c
        for c in db.query(DocumentChunk.id, DocumentChunk.text, DocumentChunk.page, DocumentChunk.start_offset).filter(
            DocumentChunk.id.in_([r.id for r, _ in picked])
        )
    }
    return [
        {"doc_id": r.document_id, "chunk_index": r.chunk_index, "page": meta[r.id].page,
         "start": meta[r.id].start_offset, "text": meta[r.id].text, "score": round(s, 4)}
        for r, s in picked
    ]  # fmt: skip
