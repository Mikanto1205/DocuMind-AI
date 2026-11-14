"""Assistant RAG : recherche vectorielle + mots-clés, calculs exacts en Python."""

import datetime as dt
import logging
import re

from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from app.core.tenant_context import require_tenant
from app.features.assistant import embeddings as embedding_service
from app.features.documents.models import Document, ExtractionField
from app.features.extraction.llm import ask_llm
from app.features.extraction.llm_guard import LLMBlocked, blocked_reason
from app.features.rules.service import parse_date, to_number

log = logging.getLogger("documind.rag")
STOP = {
    "le",
    "la",
    "les",
    "de",
    "des",
    "du",
    "un",
    "une",
    "et",
    "ou",
    "en",
    "au",
    "aux",
    "ce",
    "ces",
    "cet",
    "cette",
    "que",
    "qui",
    "quel",
    "quelle",
    "quels",
    "quelles",
    "est",
    "sont",
    "pour",
    "par",
    "sur",
    "dans",
    "avec",
    "sans",
    "combien",
    "total",
    "somme",
    "montant",
    "ont",
    "fait",
    "faire",
    "donne",
    "moi",
    "tous",
    "toutes",
}


def _period(q: str):
    today = dt.date.today()
    if "trimestre" in q:
        return dt.date(today.year, 3 * ((today.month - 1) // 3) + 1, 1), "ce trimestre"
    if "mois" in q:
        return today.replace(day=1), "ce mois"
    if "année" in q or "annee" in q:
        return dt.date(today.year, 1, 1), "cette année"
    return None, None


FOLLOW_UP_WORDS = 6  # une question courte (« et ce trimestre ? ») reprend le sujet de la précédente


def is_follow_up(question: str, previous: str | None) -> bool:
    return bool(previous) and len(question.split()) <= FOLLOW_UP_WORDS


def _facts(db: Session, question: str, previous: str | None = None) -> dict | None:
    """Faits calculés en Python. Pour une question de suivi, le fournisseur et le déclencheur (total, combien…)
    peuvent venir de la question précédente ; la période de la nouvelle question l'emporte toujours."""
    tid = require_tenant()
    q = question.lower()
    p = (previous or "").lower() if is_follow_up(question, previous) else ""
    suppliers = {
        (v or "").strip()
        for (v,) in db.query(ExtractionField.value)
        .filter(ExtractionField.tenant_id == tid, ExtractionField.name == "fournisseur")
        .limit(500)
    }

    def supplier_in(text: str) -> str | None:
        return max((s for s in suppliers if len(s) >= 3 and s.lower() in text), key=len, default=None)

    matched = supplier_in(q) or (supplier_in(p) if p else None)
    start, label = _period(q)
    if start is None and p:
        start, label = _period(p)
    trigger = r"total|somme|combien|montant"
    if not (matched or re.search(trigger, q) or (p and re.search(trigger, p))):
        return None
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(
            Document.tenant_id == tid,
            Document.doc_type == "facture",
            Document.status.in_(["a_valider", "valide", "integre"]),
        )
        .all()
    )
    total, ids = 0.0, []
    for d in docs:
        v = {f.name: f.value for f in d.fields}
        if matched and (v.get("fournisseur") or "").strip().lower() != matched.lower():
            continue
        issued = parse_date(v.get("date_emission"))
        if start and (not issued or issued < start):
            continue
        n = to_number(v.get("montant_ttc"))
        if n is None:
            continue
        total += n
        ids.append(d.id)
    return {"supplier": matched, "period": label, "count": len(ids), "total_ttc": round(total), "documents": ids}


def _keywords(text: str) -> list[str]:
    return [w for w in re.findall(r"[\w\-/]{3,}", text.lower()) if w not in STOP]


ATTACHED_BONUS = 0.3  # un document joint à la conversation passe devant à pertinence égale


def answer(
    db: Session,
    question: str,
    turns: list[dict] | None = None,
    previous: str | None = None,
    attached: list[int] | None = None,
) -> dict:
    """Réponse à une question. `turns` : derniers échanges de la conversation (contexte de l'IA) ;
    `previous` : question précédente, qui complète la recherche d'une question de suivi courte ;
    `attached` : documents joints à la conversation, favorisés par le classement. Seuls les 5 mieux classés
    (et autorisés à sortir) sont résumés pour l'IA : les documents joints ne sont pas envoyés systématiquement."""
    tid = require_tenant()
    kws = _keywords(question)
    if is_follow_up(question, previous):
        kws += [w for w in _keywords(previous or "") if w not in kws]
    kws = kws[:8]
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status != "erreur")
    )
    if kws:
        conds = []
        for k in kws:
            like = f"%{k}%"
            sub = db.query(ExtractionField.document_id).filter(
                ExtractionField.tenant_id == tid, ExtractionField.value.ilike(like)
            )
            conds += [Document.filename.ilike(like), Document.ocr_text.ilike(like), Document.id.in_(sub)]
        q = q.filter(or_(*conds))
    docs = q.order_by(Document.created_at.desc()).limit(60).all()
    by_id = {d.id: d for d in docs}

    def kw_score(d: Document) -> int:
        blob = (d.filename + " " + d.doc_type + " " + " ".join(f.value or "" for f in d.fields)).lower()
        return sum(1 for k in kws if k in blob)

    vec: list[tuple[int, float]] = []
    try:
        vec = embedding_service.search(db, question)
    except Exception as exc:
        log.info("Recherche vectorielle indisponible : %s", exc)
    missing = [i for i in [*(i for i, _ in vec), *(attached or [])] if i not in by_id]
    if missing:
        for d in (
            db.query(Document)
            .options(selectinload(Document.fields))
            .filter(Document.tenant_id == tid, Document.id.in_(missing))
        ):
            by_id[d.id] = d
    denom = max(1, len(kws))
    scores = {i: 0.5 * kw_score(d) / denom for i, d in by_id.items()}
    for i, s in vec:
        scores[i] = scores.get(i, 0.0) + s
    for i in attached or []:
        if i in by_id:
            scores[i] = scores.get(i, 0.0) + ATTACHED_BONUS
    top = [by_id[i] for i in sorted(scores, key=scores.get, reverse=True)[:5] if scores[i] > 0] or docs[:5]

    facts = _facts(db, question, previous)
    # Sources citées par leur rang [#1]… (le modèle ne recopierait pas un UUID) ; le lien utilise l'UUID
    # Un document gardé en local reste cité comme source, mais son contenu ne part pas vers le LLM
    shareable = [(n, d) for n, d in enumerate(top, 1) if not blocked_reason(d.ocr_text or "", d.doc_type)]
    context = "\n".join(
        f"[#{n}] {d.doc_type} « {d.filename} » : " + "; ".join(f"{f.name}={f.value}" for f in d.fields if f.value)[:400]
        for n, d in shareable
    )[:2600]
    facts_txt = ""
    if facts:
        who = f" du fournisseur {facts['supplier']}" if facts["supplier"] else ""
        when = f" {facts['period']}" if facts["period"] else ""
        facts_txt = f"{facts['count']} facture(s){who}{when}, total TTC = {facts['total_ttc']} (calculé exactement)."
    try:
        if top and not shareable:
            raise LLMBlocked("sources gardées en local")
        text, engine = ask_llm(question, facts_txt, context, history=turns), "groq"
    except Exception:
        engine = "recherche seule"
        text = facts_txt or (
            "Documents les plus proches : " + ", ".join(f"#{n} {d.filename}" for n, d in enumerate(top, 1))
            if top
            else "Je ne trouve pas cette information dans les documents."
        )
    if vec:
        engine += " + vectoriel"
    sources = [
        {"id": str(d.uuid), "ref": n, "filename": d.filename, "doc_type": d.doc_type, "status": d.status}
        for n, d in enumerate(top, 1)
    ]
    return {"answer": text, "facts": facts, "sources": sources, "engine": engine}
