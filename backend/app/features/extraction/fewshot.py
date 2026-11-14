"""Apprentissage par les corrections, sans réentraînement : les documents déjà validés par un humain
servent d'exemples dans le prompt (few-shot). Les corrections d'opérateurs sont prioritaires.
Seuls les documents validés avant la dernière version promue par la boucle d'apprentissage servent
(reference_service, mode « apprentissage ») : une nouvelle série d'exemples n'entre en production
qu'après avoir été évaluée sans régression sur le jeu de référence."""

import datetime as dt
import json
import re

from sqlalchemy.orm import Session, selectinload

from app.features.documents.models import Document
from app.features.quality.models import ReferenceRun
from app.features.rules.service import parse_date, to_number

DONE = ("valide", "integre")
SKIP = {"iban"}  # jamais de coordonnées bancaires d'un autre document dans le prompt
PROMOTED = ("reference", "ok")


def promoted_cutoff(db: Session, tenant_id: int) -> dt.datetime | None:
    """Date de la dernière version d'exemples promue ; None tant qu'aucune boucle n'a abouti
    (tous les documents validés servent alors, comme avant la boucle)."""
    return (
        db.query(ReferenceRun.started_at)
        .filter(
            ReferenceRun.tenant_id == tenant_id,
            ReferenceRun.mode == "apprentissage",
            ReferenceRun.status == "done",
            ReferenceRun.verdict.in_(PROMOTED),
        )
        .order_by(ReferenceRun.id.desc())
        .limit(1)
        .scalar()
    )


def _n(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def _forms(v: str) -> set[str]:
    out = {_n(v)}
    d = parse_date(v)
    if d:
        out |= {_n(d.strftime(f)) for f in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")}
    n = to_number(v)
    if n is not None and n.is_integer():
        out.add(_n(f"{n:.0f}"))
    return {x for x in out if len(x) >= 2}


def _values(doc: Document) -> dict[str, str]:
    return {
        f.name: f.value.strip()
        for f in doc.fields
        if f.name not in SKIP and f.value and f.value.strip() and f.status in ("ok", "corrige")
    }


def _excerpt(doc: Document, values: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Lignes OCR qui contiennent réellement les valeurs ; on ne garde que les champs retrouvés."""
    lines = [ln.strip() for ln in (doc.ocr_text or "").splitlines() if ln.strip()]
    norm = [_n(ln) for ln in lines]
    kept: dict[str, str] = {}
    idx: set[int] = set()
    for name, v in values.items():
        forms = _forms(v)
        hit = [i for i, nl in enumerate(norm) if any(f in nl for f in forms)]
        if hit:
            kept[name] = v
            idx.add(hit[0])
    return "\n".join(lines[i] for i in sorted(idx)[:14])[:700], kept


def build(
    db: Session,
    tenant_id: int,
    doc_type: str,
    text: str,
    n: int,
    cutoff: dt.datetime | None = None,
    exclude_id: int | None = None,
) -> str:
    """Exemples pris uniquement dans le tenant du document : jamais de données d'un autre client dans le prompt.
    cutoff : documents validés jusqu'à cette date (défaut : version promue) ; exclude_id : document évalué,
    exclu de ses propres exemples (sinon la réponse serait dans le prompt)."""
    if n <= 0 or doc_type in ("autre", "inconnu"):
        return ""
    cutoff = cutoff or promoted_cutoff(db, tenant_id)
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(
            Document.tenant_id == tenant_id,
            Document.doc_type == doc_type,
            Document.status.in_(DONE),
            Document.ocr_text.isnot(None),
        )
    )
    if cutoff is not None:
        q = q.filter(Document.validated_at <= cutoff)
    if exclude_id is not None:
        q = q.filter(Document.id != exclude_id)
    docs = q.order_by(Document.validated_at.desc()).limit(40).all()
    low = text.lower()

    def score(d: Document) -> int:
        sup = next((f.value for f in d.fields if f.name in ("fournisseur", "commercant", "nom") and f.value), "")
        return (2 if sup and sup.strip().lower() in low else 0) + (1 if d.had_corrections else 0)

    blocks: list[str] = []
    for d in sorted(docs, key=score, reverse=True):
        excerpt, kept = _excerpt(d, _values(d))
        if not kept:
            continue
        payload = {"doc_type": doc_type, "fields": {k: {"value": v, "confidence": 0.95} for k, v in kept.items()}}
        blocks.append(
            f"--- Exemple {len(blocks) + 1} ---\nExtrait :\n{excerpt}\n"
            f"Réponse :\n{json.dumps(payload, ensure_ascii=False)}"
        )
        if len(blocks) >= n:
            break
    if not blocks:
        return ""
    return (
        "EXEMPLES DÉJÀ VALIDÉS PAR UN HUMAIN (même type de document). Ils montrent seulement le format "
        "attendu : ne recopie jamais leurs valeurs.\n" + "\n".join(blocks) + "\n\n"
    )
