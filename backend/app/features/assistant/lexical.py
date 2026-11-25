"""Recherche lexicale : références exactes, expressions et mots, dans le texte intégral, le nom et les champs.

- Référence (FAC-2026-001, CMD-125…) : comparée sans casse, espaces ni tirets (« fac 2026 001 » la retrouve),
  dans les valeurs des champs, le nom du fichier et le texte OCR. Priorité maximale.
- Expression entre guillemets : présence exacte (sans casse ni accents) dans le texte.
- Mots : index plein texte PostgreSQL existant (search_vector, sans accents), classement ts_rank_cd ; si aucun
  document ne contient tous les mots, au moins l'un d'eux.
- Filtres : type, fournisseur, période (selon la base de date demandée), statut de paiement.
Toutes les requêtes sont paramétrées et limitées à l'organisation courante."""

import datetime as dt
import re

from sqlalchemy import func, literal_column, or_
from sqlalchemy.orm import Session, selectinload

from app.core.migrate import SEARCH_CONFIG
from app.features.assistant import filters as flt
from app.features.assistant.intent import Plan, norm
from app.features.documents.models import Document, ExtractionField
from app.features.extraction.pipeline import page_of

MAX_CANDIDATES = 400
EXCERPT = 220


def _tsquery(words: list[str], op: str) -> str | None:
    """« mot1:* & mot2:* » : seuls des caractères de mots, aucune syntaxe tsquery injectable."""
    clean = [w for w in (re.sub(r"\W", "", x) for x in words) if len(w) >= 2][:10]
    return f" {op} ".join(f"{w}:*" for w in clean) or None


def candidates(db: Session, tid: int, plan: Plan, keywords: list[str] | None = None, op: str = "&"):
    """Documents traités de l'organisation, restreints par type et, s'il y a des critères textuels, par
    correspondance (références, expressions, mots)."""
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(flt.PROCESSED))
    )
    if plan.doc_types:
        q = q.filter(Document.doc_type.in_(plan.doc_types))
    conds = []
    for ref in plan.references:
        key = flt.alnum(ref)
        if len(key) < 3:
            continue
        pattern = f"%{key}%"
        compact = lambda col: func.regexp_replace(func.upper(col), "[^A-Z0-9]", "", "g")  # noqa: E731
        sub = db.query(ExtractionField.document_id).filter(
            ExtractionField.tenant_id == tid, compact(ExtractionField.value).like(pattern)
        )
        conds += [
            Document.id.in_(sub),
            compact(Document.filename).like(pattern),
            compact(Document.ocr_text).like(pattern),
        ]
    cfg = literal_column(f"'{SEARCH_CONFIG}'::regconfig")
    words = [w for p in plan.phrases for w in norm(p).split()] + (keywords or [])
    tsq = _tsquery(words, op)
    if tsq:
        query = func.to_tsquery(cfg, tsq)
        value_tsv = func.to_tsvector(cfg, func.coalesce(ExtractionField.value, literal_column("''")))
        sub = db.query(ExtractionField.document_id).filter(ExtractionField.tenant_id == tid, value_tsv.op("@@")(query))
        conds += [literal_column("documents.search_vector").op("@@")(query), Document.id.in_(sub)]
    if conds:
        q = q.filter(or_(*conds))
    return q.order_by(Document.created_at.desc()).limit(MAX_CANDIDATES)


def _excerpt(d: Document, pos: int | None, length: int = 0) -> tuple[str, int | None]:
    text = d.ocr_text or ""
    if pos is None or pos < 0:
        return re.sub(r"\s+", " ", text[: 2 * EXCERPT]).strip(), None
    a, b = max(0, pos - EXCERPT), min(len(text), pos + length + EXCERPT)
    snippet = re.sub(r"\s+", " ", text[a:b]).strip()
    page = page_of(d.page_starts, pos) if d.page_starts else (1 if (d.mime_type or "").startswith("image/") else None)
    return ("…" if a else "") + snippet + ("…" if b < len(text) else ""), page


def score(d: Document, plan: Plan, keywords: list[str]) -> dict | None:
    """Pertinence lexicale d'un document et passage correspondant ; None si aucun critère textuel ne correspond."""
    v = flt.values(d)
    folded, origin = flt.fold(d.ocr_text or "")
    compact_text, compact_origin = [], []
    for i, ch in enumerate(folded):
        if ch.isalnum():
            compact_text.append(ch.upper())
            compact_origin.append(origin[i])
    compact_text = "".join(compact_text)
    best_pos, matched, total = None, [], 0.0
    for ref in plan.references:
        key = flt.alnum(ref)
        field = next((n for n, val in v.items() if key and key in flt.alnum(val)), None)
        if field:
            total += 10
            matched.append({"kind": "reference", "value": ref, "field": field})
        idx = compact_text.find(key) if key else -1
        if idx >= 0:
            total += 0 if field else 6
            best_pos = compact_origin[idx] if best_pos is None else best_pos
            if not field:
                matched.append({"kind": "reference", "value": ref, "field": None})
        elif key and key in flt.alnum(d.filename):
            total += 0 if field else 4
            matched.append({"kind": "reference", "value": ref, "field": "nom du fichier"})
    for p in plan.phrases:
        idx = folded.find(norm(p))
        if idx >= 0:
            total += 5
            best_pos = origin[idx] if best_pos is None else best_pos
            matched.append({"kind": "expression", "value": p})
    hits = 0
    fields_text = norm(" ".join(v.values()) + " " + d.filename)
    for w in keywords:
        idx = folded.find(w)
        if idx >= 0 or w in fields_text:
            hits += 1
            if idx >= 0 and best_pos is None:
                best_pos = origin[idx]
    if keywords:
        total += 2 * hits / len(keywords)
        if hits:
            matched.append({"kind": "mots", "value": hits, "of": len(keywords)})
    if (plan.references or plan.phrases or keywords) and total <= 0:
        return None
    excerpt, page = _excerpt(d, best_pos, 20)
    return {"doc": d, "score": round(total, 3), "matched": matched, "excerpt": excerpt, "page": page, "start": best_pos}


def search(db: Session, tid: int, plan: Plan, today: dt.date | None = None, limit: int = 20) -> list[dict]:
    """Documents classés par pertinence lexicale (références > expressions > mots), filtres appliqués."""
    today = today or dt.date.today()
    keywords = [] if plan.references and not plan.phrases else plan.keywords
    rows = candidates(db, tid, plan, keywords, "&").all()
    if not rows and keywords and not plan.references:
        rows = candidates(db, tid, plan, keywords, "|").all()  # aucun document avec tous les mots : au moins un
    hits = []
    for d in rows:
        if not flt.matches(d, flt.values(d), plan, today):
            continue
        h = score(d, plan, keywords)
        if h is None and (plan.references or plan.phrases):
            continue
        hits.append(h or {"doc": d, "score": 0.0, "matched": [], "excerpt": _excerpt(d, None)[0], "page": None,
                          "start": None})  # fmt: skip
    hits.sort(key=lambda h: (-h["score"], -(h["doc"].created_at.timestamp() if h["doc"].created_at else 0)))
    return hits[:limit]
