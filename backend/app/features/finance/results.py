"""Onglet « Résultats de l'analyse financière » : indicateurs, évolution des montants, répartition et tableau.

Le périmètre : documents financiers traités (à valider, validés, intégrés) de l'organisation, filtrés par
période selon la date du document (émission, paiement… ; à défaut la date d'import) ou la date d'import.
Les montants des documents signalés en double (anomalie « doublon » ouverte) sont écartés des totaux pour ne
pas être comptés deux fois ; le document reste listé."""

import datetime as dt
from collections import Counter, defaultdict
from decimal import Decimal

from sqlalchemy.orm import Session, selectinload

from app.features.assistant import filters as flt
from app.features.documents.models import Document
from app.features.finance import classify as fc
from app.features.finance.classify import FinDoc

MAX_ROWS = 2000
FLOW_CATEGORIES = ("facture", "paiement", "depense", "avoir")


def load(db: Session, tid: int) -> list[FinDoc]:
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields), selectinload(Document.anomalies))
        .filter(Document.tenant_id == tid, Document.status.in_(fc.PROCESSED))
        .order_by(Document.created_at.desc())
        .all()
    )
    out = []
    for d in docs:
        f = fc.read(d)
        if f is None:
            continue
        fc.judge(f, [a for a in d.anomalies if not a.resolved])
        out.append(f)
    fc.resolve_parties(out, [flt.values(d) for d in docs])  # NIF → nom, d'après tous les documents traités
    _dedupe(out)
    return out


def _dedupe(docs: list[FinDoc]) -> None:
    """Un montant ne compte qu'une fois : une copie est écartée si l'original qu'elle signale est lui-même compté
    (même catégorie, montant lisible) ; sinon la plus ancienne copie tient lieu d'original."""
    by_id = {f.doc.id: f for f in docs}
    groups: dict[int, list[FinDoc]] = defaultdict(list)
    for f in docs:
        rel = next((a.related_document_id for a in f.open_anomalies if a.kind == "doublon"), None)
        if rel and rel != f.doc.id:
            groups[rel].append(f)
    for rel, copies in groups.items():
        orig = by_id.get(rel)
        counted = orig is not None and orig.category == copies[0].category and orig.amount is not None
        copies.sort(key=lambda f: f.doc.id)
        for i, f in enumerate(copies):
            f.duplicate = counted or i > 0


def when(f: FinDoc, basis: str) -> dt.date | None:
    if basis == "import":
        return f.doc.created_at.date() if f.doc.created_at else None
    return f.date


def in_period(docs: list[FinDoc], start: dt.date | None, end: dt.date | None, basis: str) -> list[FinDoc]:
    if not start and not end:
        return docs
    out = []
    for f in docs:
        w = when(f, basis)
        if w and (not start or w >= start) and (not end or w <= end):
            out.append(f)
    return out


def _bucket(d: dt.date, unit: str) -> dt.date:
    if unit == "day":
        return d
    if unit == "week":
        return d - dt.timedelta(days=d.weekday())
    return d.replace(day=1)


def _next(d: dt.date, unit: str) -> dt.date:
    if unit == "day":
        return d + dt.timedelta(days=1)
    if unit == "week":
        return d + dt.timedelta(days=7)
    return (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)


def _unit(start: dt.date, end: dt.date) -> str:
    days = (end - start).days
    return "day" if days <= 31 else "week" if days <= 120 else "month"


def evolution(docs: list[FinDoc], start: dt.date | None, end: dt.date | None, basis: str) -> dict:
    """Montants par période et par catégorie, une série par devise (jamais additionnées entre elles)."""
    dated = [(when(f, basis), f) for f in docs if f.amount is not None and not f.duplicate and f.category != "releve"]
    dated = [(w, f) for w, f in dated if w]
    if not dated:
        return {"unit": "month", "series": []}
    lo = start or min(w for w, _ in dated)
    hi = end or max(w for w, _ in dated)
    unit = _unit(lo, hi)
    keys = []
    b = _bucket(lo, unit)
    while b <= hi and len(keys) < 400:
        keys.append(b)
        b = _next(b, unit)
    by_cur: dict[str, dict[dt.date, dict[str, Decimal]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(Decimal))
    )
    counts: Counter = Counter()
    for w, f in dated:
        by_cur[f.currency][_bucket(w, unit)][f.category] += f.amount
        counts[f.currency] += 1
    series = []
    for cur in sorted(by_cur, key=lambda c: (-counts[c], c)):
        points = [
            {"period": k.isoformat(), **{c: float(by_cur[cur][k].get(c, Decimal(0))) for c in FLOW_CATEGORIES}}
            for k in keys
        ]
        series.append({"currency": cur, "documents": counts[cur], "points": points})
    return {"unit": unit, "series": series}


def amounts(docs: list[FinDoc]) -> list[dict]:
    """Totaux par devise et par catégorie (factures, paiements, dépenses, avoirs), doublons écartés."""
    sums: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    counts: dict[str, Counter] = defaultdict(Counter)
    for f in docs:
        if f.amount is None or f.duplicate or f.category == "releve":
            continue
        sums[f.currency][f.category] += f.amount
        counts[f.currency][f.category] += 1
    out = [
        {
            "currency": cur,
            "documents": sum(counts[cur].values()),
            **{c: float(sums[cur][c]) for c in FLOW_CATEGORIES},
            "counts": {c: counts[cur][c] for c in FLOW_CATEGORIES},
        }
        for cur in sums
    ]
    return sorted(out, key=lambda x: (-x["documents"], x["currency"]))


def anomaly_types(docs: list[FinDoc]) -> list[dict]:
    fam: dict[str, dict] = {}
    for f in docs:
        for a in f.open_anomalies:
            key = fc.classify_anomaly(a.kind, a.message)
            item = fam.setdefault(key, {"key": key, "label": fc.ANOMALY_FAMILIES[key], "count": 0, "documents": set()})
            item["count"] += 1
            item["documents"].add(f.doc.id)
    out = [{**x, "documents": len(x["documents"])} for x in fam.values()]
    return sorted(out, key=lambda x: -x["count"])


def row(f: FinDoc) -> dict:
    return {
        "id": str(f.doc.uuid),
        "filename": f.doc.filename,
        "doc_type": f.doc.doc_type,
        "type_label": f.type_label,
        "category": f.category,
        "direction": f.direction,
        "party": f.party,
        "party_role": f.party_role,
        "amount": float(f.amount) if f.amount is not None else None,
        "amount_source": f.amount_source,
        "party_source": f.party_source,
        "currency": f.currency if f.amount is not None else None,
        "date": f.date.isoformat() if f.date else None,
        "date_source": f.date_source,
        "imported_at": f.doc.created_at.isoformat() if f.doc.created_at else None,
        "status": f.doc.status,
        "verdict": f.verdict,
        "reasons": f.reasons,
        "anomalies": len(f.open_anomalies),
        "duplicate": f.duplicate,
    }


def compute(db: Session, tid: int, start: dt.date | None, end: dt.date | None, basis: str) -> dict:
    all_docs = load(db, tid)
    docs = in_period(all_docs, start, end, basis)
    verdicts = Counter(f.verdict for f in docs)
    n = len(docs)
    previous = None
    if start and end:  # même durée juste avant : comparaison du nombre de documents analysés
        span = end - start
        previous = len(in_period(all_docs, start - span - dt.timedelta(days=1), start - dt.timedelta(days=1), basis))
    notes = []
    dup = sum(1 for f in docs if f.duplicate and f.amount is not None)
    if dup:
        notes.append(f"{dup} document(s) signalé(s) en double : leur montant n'est pas compté deux fois.")
    missing = sum(1 for f in docs if f.amount is None and f.category != "releve")
    if missing:
        notes.append(f"{missing} document(s) sans montant lisible : comptés dans les résultats, pas dans les montants.")
    by_import = sum(1 for f in docs if f.date_source == "import")
    if by_import and basis == "document":
        notes.append(f"{by_import} document(s) sans date lisible : datés par leur date d'import.")
    if any(x["currency"] == fc.NO_CURRENCY for x in amounts(docs)):
        notes.append("Certains montants n'ont pas de devise lue : ils sont présentés à part (« devise non précisée »).")
    if not fc.own_names():
        notes.append(
            "Les factures sont traitées comme des factures fournisseurs : renseignez FINANCE_OWN_NAMES (nom ou NIF "
            "de votre organisation) pour reconnaître vos factures clients."
        )
    return {
        "period": {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None},
        "basis": basis,
        "kpis": {
            "analyzed": n,
            "previous": previous,
            "conformes": verdicts["conforme"],
            "a_verifier": verdicts["a_verifier"],
            "anomalies": verdicts["anomalie"],
            "validated": sum(1 for f in docs if f.doc.status in fc.VALIDATED),
        },
        "amounts": amounts(docs),
        "by_type": [
            {"category": c, "label": fc.CATEGORIES[c], "count": k}
            for c, k in Counter(f.category for f in docs).most_common()
        ],
        "evolution": evolution(docs, start, end, basis),
        "anomaly_types": anomaly_types(docs),
        "rows": [row(f) for f in docs[:MAX_ROWS]],
        "truncated": n > MAX_ROWS,
        "notes": notes,
    }
