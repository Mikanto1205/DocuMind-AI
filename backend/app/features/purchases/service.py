"""Analyse des achats : instantané des documents d'achat (chargé une fois par requête) et vues dérivées.

Dépenses = factures fournisseurs (copies en double écartées) ; les devises ne sont jamais additionnées : les vues
portent sur la devise principale, les autres sont signalées. Les factures émises par l'organisation (réglage
FINANCE_OWN_NAMES) sont des ventes et sont exclues."""

import datetime as dt
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy.orm import Session, selectinload

from app.features.assistant import filters as flt
from app.features.contracts.models import ContractAnalysis
from app.features.contracts.text import fold
from app.features.documents.models import Document, DocumentLine, ValidationEvent
from app.features.finance import classify as fc
from app.features.purchases import controls, matching
from app.features.purchases import documents as pd
from app.features.purchases.models import PurchaseAnomalyState, PurchaseLink

STATUSES = {
    "nouvelle": "Nouvelle",
    "a_examiner": "À examiner",
    "en_cours": "En cours de traitement",
    "resolue": "Résolue",
    "ignoree": "Ignorée",
}
OPEN = ("nouvelle", "a_examiner", "en_cours")
LEVEL_RANK = {"eleve": 3, "modere": 2, "faible": 1}


@dataclass
class Snapshot:
    docs: list[pd.PurchaseDoc]
    dossiers: list[matching.Dossier]
    anomalies: list[dict]
    decisions: dict
    suggestions: list[dict]
    own_hint: list[dict]


def snapshot(db: Session, tid: int) -> Snapshot:
    rows = (
        db.query(Document)
        .options(selectinload(Document.fields), selectinload(Document.anomalies))
        .filter(Document.tenant_id == tid, Document.status.in_(flt.PROCESSED))
        .all()
    )
    lines = defaultdict(list)
    for ln in db.query(DocumentLine).filter(DocumentLine.tenant_id == tid).order_by(DocumentLine.line_no):
        lines[ln.document_id].append(ln)
    contract_cat = {
        a.document_id: a.category for a in db.query(ContractAnalysis).filter(ContractAnalysis.tenant_id == tid)
    }
    docs = [p for d in rows if (p := pd.read(d, lines[d.id], contract_cat.get(d.id)))]
    decisions = {
        (lk.doc_a, lk.doc_b): lk.decision for lk in db.query(PurchaseLink).filter(PurchaseLink.tenant_id == tid)
    }
    # Copies importées en double : signalées comme doublons, mais hors rapprochement (pas de dossier en double)
    ids = {d.id for d in docs}
    primary = [
        d for d in docs if not any(a.kind == "doublon" and a.related_document_id in ids for a in d.system_anomalies)
    ]
    dossiers = matching.build(primary, decisions)
    states = {s.key: s for s in db.query(PurchaseAnomalyState).filter(PurchaseAnomalyState.tenant_id == tid)}
    anomalies = controls.detect(docs, dossiers)
    for a in anomalies:
        st = states.get(a["key"])
        a["status"] = st.status if st else "nouvelle"
        a["status_label"] = STATUSES[a["status"]]
        a["status_note"] = st.note if st else None
        a["status_at"] = st.updated_at.isoformat() if st else None
    anomalies.sort(key=lambda a: (a["status"] not in OPEN, -LEVEL_RANK[a["level"]], a["detected_at"] or ""))
    return Snapshot(
        docs, dossiers, anomalies, decisions, matching.suggestions(primary, dossiers, decisions), own_hint(docs)
    )


def own_hint(docs: list[pd.PurchaseDoc]) -> list[dict]:
    """Organisation probable (sans l'appliquer) : un nom à la fois émetteur et client de factures."""
    if fc.own_names():
        return []
    issuers = Counter(fold(d.supplier) for d in docs if d.kind == "facture" and d.supplier)
    clients = Counter(fold(d.client) for d in docs if d.kind == "facture" and d.client)
    names = {fold(d.supplier): d.supplier for d in docs if d.supplier}
    return [{"name": names[k], "issued": n, "received": clients[k]} for k, n in issuers.items() if clients.get(k)]


def _deduped(docs):
    """Copies signalées en double (anomalie « doublon ») écartées des montants."""
    return [d for d in docs if not any(a.kind == "doublon" for a in d.system_anomalies)]


def in_period(docs, start, end):
    return [d for d in docs if (not start or (d.date and d.date >= start)) and (not end or (d.date and d.date <= end))]


def _invoices(docs):
    return [d for d in _deduped(docs) if d.kind == "facture" and d.amount]


def main_currency(invoices) -> str | None:
    known = Counter(d.currency for d in invoices if d.currency and d.currency != fc.NO_CURRENCY)
    return known.most_common(1)[0][0] if known else None


def _totals_note(invoices, cur) -> list[str]:
    others = defaultdict(float)
    for d in invoices:
        if d.currency != cur:
            others[d.currency or fc.NO_CURRENCY] += d.amount
    return [f"{n:,.0f} {c} non additionné(s) à la devise principale.".replace(",", " ") for c, n in others.items()]


def _supplier_rows(docs, anomalies) -> list[dict]:
    by: dict[str, dict] = {}
    for d in _deduped(docs):
        key = pd.supplier_key(d)
        if not key:
            continue
        s = by.setdefault(
            key,
            {
                "key": key,
                "name": d.supplier or f"NIF {d.supplier_nif}",
                "nif": set(),
                "orders": 0,
                "invoices": 0,
                "deliveries": 0,
                "amounts": defaultdict(float),
                "late": None,
                "anomalies": 0,
                "documents": 0,
            },
        )
        s["documents"] += 1
        if d.supplier_nif:
            s["nif"].add(d.supplier_nif)
        s["orders"] += d.kind == "bon_commande"
        s["deliveries"] += d.kind == "bon_livraison"
        if d.kind == "facture":
            s["invoices"] += 1
            if d.amount:
                s["amounts"][d.currency or fc.NO_CURRENCY] += d.amount
    for a in anomalies:
        if a["status"] in OPEN:
            for k in {pd.supplier_key(d) for d in docs if d.uuid in {x["id"] for x in a["documents"]}}:
                if k in by:
                    by[k]["anomalies"] += 1
    out = []
    for s in by.values():
        cur, total = max(s["amounts"].items(), key=lambda x: x[1], default=(None, 0.0))
        out.append(
            {
                **{k: v for k, v in s.items() if k not in ("nif", "amounts")},
                "nif": ", ".join(sorted(s["nif"])) or None,
                "total": round(total, 2),
                "currency": cur,
                "average": round(total / s["invoices"], 2) if s["invoices"] and total else None,
                "other_currencies": len(s["amounts"]) > 1,
            }
        )
    return sorted(out, key=lambda s: -s["total"])


def _monthly(invoices, cur) -> list[dict]:
    m = defaultdict(float)
    for d in invoices:
        if d.currency == cur and d.date:
            m[d.date.strftime("%Y-%m")] += d.amount
    if not m:
        return []
    keys = sorted(m)
    y, mo = map(int, keys[0].split("-"))
    out = []
    while f"{y:04d}-{mo:02d}" <= keys[-1]:
        k = f"{y:04d}-{mo:02d}"
        out.append({"month": k, "amount": round(m.get(k, 0.0), 2)})
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return out


def _categories(invoices, cur) -> list[dict]:
    c = defaultdict(float)
    for d in invoices:
        if d.currency == cur:
            c[d.category] += d.amount
    total = sum(c.values())
    return [
        {"label": k, "amount": round(v, 2), "share": round(100 * v / total, 1) if total else 0}
        for k, v in sorted(c.items(), key=lambda x: -x[1])
    ]


def doc_row(d: pd.PurchaseDoc, anomalies: list[dict]) -> dict:
    n = sum(1 for a in anomalies if a["status"] in OPEN and d.uuid in {x["id"] for x in a["documents"]})
    # Référence propre au document d'abord (un bon de livraison cite aussi la commande : ce n'est pas la sienne)
    own = {"facture": "invoice", "bon_commande": "order", "bon_livraison": "delivery", "devis": "quote",
           "avoir": "credit"}.get(d.kind)  # fmt: skip
    ref = (d.refs.get(own) if own else None) or next(
        (d.refs.get(k) for k in ("invoice", "order", "delivery", "quote", "credit", "reference") if d.refs.get(k)), None
    )
    return {
        "id": d.uuid,
        "filename": d.filename,
        "kind": d.kind,
        "kind_label": pd.LABELS[d.kind],
        "supplier": d.supplier,
        "reference": ref,
        "date": d.date.isoformat() if d.date else None,
        "amount": d.amount,
        "currency": d.currency,
        "status": d.status,
        "anomalies": n,
        "category": d.category,
        "imported_at": d.created_at.isoformat() if d.created_at else None,
    }


def overview(snap: Snapshot, start, end) -> dict:
    docs = in_period(snap.docs, start, end)
    inv = _invoices(docs)
    cur = main_currency(inv)
    ids = {d.uuid for d in docs}
    anomalies = [a for a in snap.anomalies if any(x["id"] in ids for x in a["documents"])]
    dossiers = [k for k in snap.dossiers if any(m.uuid in ids for m in k.members)]
    status = Counter(k.status for k in dossiers)
    suppliers = _supplier_rows(docs, anomalies)
    notes = _totals_note(inv, cur)
    if not any(d.kind == "bon_commande" for d in snap.docs):
        notes.append("Aucun bon de commande importé : les contrôles facture ↔ commande ne peuvent pas être faits.")
    notes.append("Budgets : aucun budget n'est enregistré dans DocuMind, le dépassement budgétaire n'est pas contrôlé.")
    return {
        "currency": cur,
        "kpis": {
            "total": round(sum(d.amount for d in inv if d.currency == cur), 2) if cur else None,
            "invoices": len(inv),
            "orders": sum(1 for d in docs if d.kind == "bon_commande"),
            "suppliers": len({pd.supplier_key(d) for d in docs if pd.supplier_key(d)}),
            "anomalies": sum(1 for a in anomalies if a["status"] in OPEN),
            "high": sum(1 for a in anomalies if a["status"] in OPEN and a["level"] == "eleve"),
        },
        "monthly": _monthly(inv, cur),
        "categories": _categories(inv, cur),
        "top_suppliers": [s for s in suppliers if s["currency"] == cur][:5],
        "recent_anomalies": [a for a in anomalies if a["status"] in OPEN][:5],
        "reconciliation": {
            "dossiers": len(dossiers),
            "conformes": status["conforme"],
            "ecarts": status["ecart"],
            "incomplets": status["incomplet"],
            "rate": round(100 * status["conforme"] / len(dossiers), 1) if dossiers else None,
        },
        "latest": [
            doc_row(d, anomalies)
            for d in sorted(docs, key=lambda d: d.created_at or dt.datetime.min.replace(tzinfo=dt.UTC), reverse=True)[
                :5
            ]
        ],
        "notes": notes,
        "own_hint": snap.own_hint,
    }


def spending(snap: Snapshot, start, end, supplier: str | None, category: str | None, kind: str | None) -> dict:
    docs = in_period(snap.docs, start, end)
    if supplier:
        docs = [d for d in docs if pd.supplier_key(d) == supplier]
    if category:
        docs = [d for d in docs if d.category == category]
    pool = [d for d in _deduped(docs) if d.amount and d.kind == (kind or "facture")]
    cur = main_currency(pool) or main_currency(_invoices(snap.docs))
    comparison = None
    if start and end:
        span = end - start
        prev = [
            d
            for d in _deduped(in_period(snap.docs, start - span - dt.timedelta(days=1), start - dt.timedelta(days=1)))
            if d.amount
            and d.kind == (kind or "facture")
            and d.currency == cur
            and (not supplier or pd.supplier_key(d) == supplier)
            and (not category or d.category == category)
        ]
        now = sum(d.amount for d in pool if d.currency == cur)
        before = sum(d.amount for d in prev)
        comparison = {
            "current": round(now, 2),
            "previous": round(before, 2),
            "change": round(100 * (now - before) / before, 1) if before else None,
            "previous_start": (start - span - dt.timedelta(days=1)).isoformat(),
            "previous_end": (start - dt.timedelta(days=1)).isoformat(),
        }
    by_supplier = defaultdict(float)
    for d in pool:
        if d.currency == cur:
            by_supplier[d.supplier or "Fournisseur non identifié"] += d.amount
    return {
        "currency": cur,
        "monthly": _monthly(pool, cur),
        "categories": _categories(pool, cur),
        "suppliers": [
            {"label": k, "amount": round(v, 2)} for k, v in sorted(by_supplier.items(), key=lambda x: -x[1])[:10]
        ],
        "comparison": comparison,
        "prices": price_history(snap.docs),
        "filters": {
            "suppliers": sorted(
                {(pd.supplier_key(d), d.supplier) for d in snap.docs if pd.supplier_key(d) and d.supplier},
                key=lambda x: x[1],
            ),
            "categories": sorted({d.category for d in snap.docs}),
        },
        "notes": _totals_note(pool, cur),
    }


def price_history(docs: list[pd.PurchaseDoc]) -> list[dict]:
    """Prix unitaires d'un même article dans le temps (devis, commandes, factures), quand il apparaît plusieurs fois."""
    groups: list[dict] = []
    for d in sorted(docs, key=lambda d: d.date or dt.date.min):
        if d.kind not in ("devis", "bon_commande", "facture", "catalogue"):
            continue
        for ln in d.lines:
            if ln.unit_price is None:
                continue
            # Même article = mêmes trois premiers mots significatifs (pas de rapprochement approximatif)
            words = [w for w in re.findall(r"[a-z0-9]{3,}", fold(ln.description)) if w not in ("les", "des", "pour")]
            key = " ".join(words[:3])
            g = next((g for g in groups if g["key"] == key), None)
            if g is None:
                g = {"key": key, "article": ln.description, "points": []}
                groups.append(g)
            g["points"].append(
                {
                    "date": d.date.isoformat() if d.date else None,
                    "price": ln.unit_price,
                    "currency": d.currency,
                    "supplier": d.supplier,
                    "document": pd.LABELS[d.kind],
                }
            )
    return [{"article": g["article"], "points": g["points"]} for g in groups if len(g["points"]) >= 2]


def suppliers(snap: Snapshot, start, end) -> list[dict]:
    docs = in_period(snap.docs, start, end)
    ids = {d.uuid for d in docs}
    return _supplier_rows(docs, [a for a in snap.anomalies if any(x["id"] in ids for x in a["documents"])])


def supplier_detail(snap: Snapshot, key: str) -> dict | None:
    docs = [d for d in snap.docs if pd.supplier_key(d) == key]
    if not docs:
        return None
    ids = {d.uuid for d in docs}
    anomalies = [a for a in snap.anomalies if any(x["id"] in ids for x in a["documents"])]
    inv = _invoices(docs)
    cur = main_currency(inv)
    prices = [
        {
            "article": ln.description,
            "quantity": ln.quantity,
            "price": ln.unit_price,
            "currency": d.currency,
            "date": d.date.isoformat() if d.date else None,
            "document": pd.LABELS[d.kind],
        }
        for d in docs
        for ln in d.lines
        if ln.unit_price is not None
    ]
    return {
        "key": key,
        "name": next((d.supplier for d in docs if d.supplier), None),
        "nif": sorted({d.supplier_nif for d in docs if d.supplier_nif}),
        "categories": [c for c, _ in Counter(d.category for d in docs).most_common()],
        "documents": [
            doc_row(d, snap.anomalies) for d in sorted(docs, key=lambda d: d.date or dt.date.min, reverse=True)
        ],
        "monthly": _monthly(inv, cur),
        "currency": cur,
        "prices": prices[:30],
        "anomalies": anomalies,
        "notes": [
            "Aucune note de performance : délais et qualité de livraison ne sont pas mesurables sans dates de "
            "livraison prévues sur les commandes."
        ],
    }


def dossier_view(k: matching.Dossier) -> dict:
    return {
        "key": k.key,
        "status": k.status,
        # Intitulé : première référence lue (commande, facture, devis, livraison, avoir), sinon le nom du fichier
        "label": next(
            (
                m.refs[r]
                for r in ("order", "invoice", "quote", "delivery", "credit", "reference")
                for m in k.members
                if m.refs.get(r)
            ),
            k.members[0].filename,
        ),
        "supplier": next((m.supplier for m in k.members if m.supplier), None),
        "members": [
            {
                "id": m.uuid,
                "kind": m.kind,
                "kind_label": pd.LABELS[m.kind],
                "filename": m.filename,
                "reference": doc_row(m, []).get("reference"),
                "amount": m.amount,
                "currency": m.currency,
                "date": m.date.isoformat() if m.date else None,
            }
            for m in k.members
        ],
        "reasons": k.reasons,
        "missing": k.missing,
        "items": k.items,
        "gaps": [{**g, "values": [{"label": a, "value": b} for a, b in g["values"]]} for g in k.gaps],
    }


def document_detail(db: Session, snap: Snapshot, doc: Document) -> dict | None:
    d = next((x for x in snap.docs if x.id == doc.id), None)
    if d is None:
        return None
    dossier = next((k for k in snap.dossiers if any(m.id == d.id for m in k.members)), None)
    events = (
        db.query(ValidationEvent)
        .filter(ValidationEvent.document_id == doc.id)
        .order_by(ValidationEvent.created_at.desc())
        .limit(20)
        .all()
    )
    return {
        **doc_row(d, snap.anomalies),
        "supplier_nif": d.supplier_nif,
        "client": d.client,
        "refs": {k: v for k, v in d.refs.items() if v},
        "fields": [{"name": k, "value": v} for k, v in d.values.items()],
        "lines": [ln.__dict__ for ln in d.lines],
        "ocr_excerpt": (doc.ocr_text or "")[:1500],
        "dossier": dossier_view(dossier) if dossier else None,
        "controls": [a for a in snap.anomalies if d.uuid in {x["id"] for x in a["documents"]}],
        "system_anomalies": [
            {"kind": a.kind, "message": a.message, "severity": a.severity} for a in d.system_anomalies
        ],
        "history": [
            {
                "action": e.action,
                "user": e.user.full_name if e.user else None,
                "at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }
