"""Mapping ERP par apprentissage : TF-IDF + cosine similarity.
Apprend à partir des alias approuvés (FieldAlias) du tenant et propose des correspondances."""

import logging

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.tenant_context import require_tenant
from app.features.extraction.models import FieldAlias
from app.features.integrations import mapping as mapping_service

log = logging.getLogger("documind.ml_mapping")
_cache: dict[int, dict] = {}  # tenant_id → {"model", "sources", "aliases"}


def _train(db: Session, tid: int) -> dict:
    sources = list(mapping_service.SOURCES)
    aliases = [
        (a.alias, a.canonical)
        for a in db.query(FieldAlias).filter(FieldAlias.tenant_id == tid, FieldAlias.status == "validee")
    ]
    aliases.extend(dict(mapping_service.ALIASES).items())
    vocab = list(sources) + [a for a, _ in aliases]
    entry = {"model": None, "sources": sources, "aliases": aliases}
    if vocab:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True)
        vectorizer.fit(vocab)
        entry["model"] = vectorizer
    _cache[tid] = entry
    return entry


def suggest(db: Session, targets: list[str]) -> dict:
    if not settings.ML_MAPPING_ENABLED:
        return mapping_service.suggest(targets)  # alias + similarité de noms, sans apprentissage
    tid = require_tenant()
    entry = _cache.get(tid) or _train(db, tid)
    vectorizer = entry["model"]
    if vectorizer is None:
        return mapping_service.suggest(targets)
    sources, aliases = entry["sources"], entry["aliases"]
    source_docs = []
    for s in sources:
        alias_list = [a for a, c in aliases if c == s]
        source_docs.append(" ".join([s] + alias_list))
    src_matrix = vectorizer.transform(source_docs)
    out = {}
    for t in targets:
        if not isinstance(t, str) or not t.strip():
            continue
        vec = vectorizer.transform([t.lower()])
        sims = cosine_similarity(vec, src_matrix)[0]
        best_idx = int(np.argmax(sims))
        best_score = float(sims[best_idx])
        out[t] = {
            "source": sources[best_idx] if best_score >= 0.35 else None,
            "score": round(best_score, 2),
            "method": "ml",
        }
    return out


def invalidate() -> None:
    _cache.clear()
