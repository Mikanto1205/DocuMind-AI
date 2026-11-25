"""Modèle Groq en production pour un tenant : celui de la dernière configuration adoptée, sinon GROQ_MODEL.

Lu à chaque appel d'extraction (llm._chat) ; mis en cache quelques secondes pour ne pas interroger la base à
chaque document, avec invalidation immédiate dans le processus qui adopte. Les autres processus (worker Kafka)
voient le changement au plus tard après CACHE_SECONDS."""

import hashlib
import logging
import time

from app.core.config import settings
from app.core.tenant_context import get_tenant

log = logging.getLogger("documind.ai_config")
CACHE_SECONDS = 30
_cache: dict[int, tuple[float, str | None]] = {}


def adopted_model(tid: int) -> str | None:
    """Modèle de la configuration active du tenant, ou None (aucune adoption) ; mis en cache."""
    now = time.monotonic()
    hit = _cache.get(tid)
    if hit and now - hit[0] < CACHE_SECONDS:
        return hit[1]
    from app.core.database import SessionLocal
    from app.features.extraction.models import AIConfiguration

    with SessionLocal() as db:
        model = (
            db.query(AIConfiguration.model)
            .filter(AIConfiguration.tenant_id == tid, AIConfiguration.active.is_(True))
            .order_by(AIConfiguration.id.desc())
            .limit(1)
            .scalar()
        )
    _cache[tid] = (now, model)
    return model


def active_model(tid: int | None = None) -> str:
    """Modèle à utiliser maintenant. Jamais bloquant : en cas d'erreur de lecture, GROQ_MODEL."""
    tid = tid if tid is not None else get_tenant()
    if tid is None:
        return settings.GROQ_MODEL
    try:
        return adopted_model(tid) or settings.GROQ_MODEL
    except Exception:
        log.exception("Configuration IA illisible : modèle par défaut utilisé")
        return settings.GROQ_MODEL


def invalidate(tid: int | None = None) -> None:
    if tid is None:
        _cache.clear()
    else:
        _cache.pop(tid, None)


def prompt_version() -> str:
    """Version des consignes envoyées au modèle : empreinte du prompt système et du gabarit (change avec eux)."""
    from app.features.extraction.llm import SYSTEM_PROMPT, USER_PROMPT

    return "p-" + hashlib.sha256((SYSTEM_PROMPT + USER_PROMPT).encode()).hexdigest()[:8]
