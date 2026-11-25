"""Calculs et comparaisons sur les données extraites — jamais confiés au LLM.

Sélection par requête paramétrée (organisation, type, statut de traitement), puis filtres exacts (fournisseur,
période selon la base de date, statut de paiement) et agrégation en Python sur des nombres décimaux. Les
montants de devises différentes ne sont jamais additionnés ensemble. Chaque résultat indique le nombre de
documents pris en compte, ceux écartés (montant absent ou illisible) et la part de données non validées."""

import datetime as dt
from decimal import Decimal

from sqlalchemy.orm import Session, selectinload

from app.features.assistant import filters as flt
from app.features.assistant.intent import BASIS_LABELS, TYPE_LABELS, Plan
from app.features.documents.models import Document
from app.features.extraction import aliases as alias_service
from app.features.integrations.transform import CURRENCIES
from app.features.rules.service import parse_date, to_number

METRICS = {"count": "Nombre", "sum": "Total", "avg": "Moyenne", "min": "Minimum", "max": "Maximum"}
FIELD_LABELS = {"montant_ttc": "montant TTC", "montant_ht": "montant HT", "tva": "TVA", "montant": "montant"}
PAYMENT_LABELS = {"paye": "payée", "impaye": "impayée", "en_retard": "en retard", "partiel": "partiellement payée"}
MAX_ROWS = 50


def currency(v: dict) -> str:
    raw = (v.get("devise") or "").strip()
    if not raw:
        return "devise non précisée"
    return CURRENCIES.get(raw.lower().strip(" ."), raw.upper() if len(raw) == 3 and raw.isalpha() else raw)


def select(db: Session, tid: int, plan: Plan, today: dt.date, doc_ids: set[int] | None = None) -> list[Document]:
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(flt.PROCESSED))
    )
    if plan.doc_types:
        q = q.filter(Document.doc_type.in_(plan.doc_types))
    if doc_ids is not None:
        q = q.filter(Document.id.in_(doc_ids or {0}))
    if plan.period and plan.date_basis == "traitement":  # date de traitement : filtrée directement en base
        q = q.filter(
            Document.created_at >= dt.datetime.combine(plan.period.start, dt.time.min, dt.UTC),
            Document.created_at < dt.datetime.combine(plan.period.end + dt.timedelta(days=1), dt.time.min, dt.UTC),
        )
    return [d for d in q.order_by(Document.created_at.desc()).all() if flt.matches(d, flt.values(d), plan, today)]


def _row(d: Document, v: dict, plan: Plan, today: dt.date, amount) -> dict:
    when = flt.doc_date(d, v, plan.date_basis)
    return {
        "id": str(d.uuid), "filename": d.filename, "doc_type": d.doc_type, "doc_type_label": d.doc_type_label,
        "status": d.status, "validated": d.status in flt.VALIDATED,
        "supplier": v.get("fournisseur") or v.get("emetteur") or v.get("commercant"),
        "reference": v.get("numero_facture") or v.get("numero_commande") or v.get("numero_livraison"),
        "date": when.isoformat() if when else None, "amount": float(amount) if amount is not None else None,
        "currency": currency(v) if amount is not None else None,
        "payment": PAYMENT_LABELS.get(flt.payment_status(v, today)) if d.doc_type == "facture" else None,
    }  # fmt: skip


def compute(db: Session, tid: int, plan: Plan, today: dt.date | None = None) -> dict:
    """Résultat exact d'une question de calcul (nombre, total, moyenne, minimum, maximum)."""
    today = today or dt.date.today()
    docs = select(db, tid, plan, today)
    metric = plan.metric or "count"
    field = plan.amount_field
    groups: dict[str, list[Decimal]] = {}
    rows, missing = [], []
    for d in docs:
        v = flt.values(d)
        raw = v.get(field) or (v.get("montant") if field == "montant_ttc" else None)
        n = to_number(raw) if raw else None
        amount = Decimal(str(n)) if n is not None else None
        if metric != "count":
            if amount is None:
                missing.append({"id": str(d.uuid), "filename": d.filename})
            else:
                groups.setdefault(currency(v), []).append(amount)
        rows.append(_row(d, v, plan, today, amount))
    by_currency = []
    for cur, vals in sorted(groups.items(), key=lambda x: -len(x[1])):
        total = sum(vals, Decimal(0))
        stats = {"sum": float(total), "avg": float(total / len(vals)), "min": float(min(vals)), "max": float(max(vals))}
        by_currency.append({"currency": cur, "count": len(vals), **stats})
    notes = []
    if metric != "count" and len(by_currency) > 1:
        notes.append("Plusieurs devises : un résultat par devise (jamais additionnées entre elles).")
    if missing:
        notes.append(
            f"{len(missing)} document(s) écarté(s) du calcul : {FIELD_LABELS.get(field, field)} absent ou illisible."
        )
    unvalidated = sum(1 for r in rows if not r["validated"])
    if unvalidated:
        notes.append(
            f"{unvalidated} document(s) pris en compte ne sont pas encore validés (valeurs extraites non vérifiées)."
        )
    if plan.payment:
        no_data = sum(1 for d in docs if not flt.has_payment_data(flt.values(d)))
        notes.append("Statut de paiement déduit des données : payée si une date ou un montant de paiement est "
                     "enregistré, sinon impayée (en retard si l'échéance est dépassée)."
                     + (f" {no_data} facture(s) sans aucune donnée de paiement." if no_data else ""))  # fmt: skip
        if plan.payment == "partiel" and not any(flt.has_payment_data(flt.values(d)) for d in docs):
            notes.append("Paiements partiels : aucune donnée de montant payé ou de reste à payer dans les documents.")
    return {
        "metric": metric, "metric_label": METRICS[metric], "field": field,
        "field_label": FIELD_LABELS.get(field, field), "doc_types": plan.doc_types,
        "doc_label": ", ".join(TYPE_LABELS.get(t, t) for t in plan.doc_types) or "documents",
        "basis": plan.date_basis, "basis_label": BASIS_LABELS.get(plan.date_basis or ""),
        "period": plan.period.label if plan.period else None, "supplier": plan.supplier,
        "payment": PAYMENT_LABELS.get(plan.payment or ""), "count": len(docs), "by_currency": by_currency,
        "missing": missing[:20], "validated": len(rows) - unvalidated, "unvalidated": unvalidated,
        "documents": rows[:MAX_ROWS], "truncated": len(rows) > MAX_ROWS, "notes": notes,
    }  # fmt: skip


def payment_delay(v: dict) -> int | None:
    """Délai de paiement accordé, en jours : échéance moins date d'émission."""
    a, b = parse_date(v.get("date_emission") or v.get("date")), parse_date(v.get("echeance"))
    return (b - a).days if a and b and b >= a else None


def compare(docs: list[Document], today: dt.date | None = None) -> dict:
    """Tableau comparatif construit par le serveur : champs communs (et délai de paiement calculé)."""
    today = today or dt.date.today()
    types = {d.doc_type for d in docs}
    preferred = [f for t in types for f in alias_service.CANON.get(t, [])]
    vals = [flt.values(d) for d in docs]
    present = [f for f in dict.fromkeys(preferred) if any(v.get(f) for v in vals)]
    others = [f for f in dict.fromkeys(k for v in vals for k in v) if f not in present]
    fields = (present + [f for f in others if sum(1 for v in vals if v.get(f)) >= 2])[:14]
    rows = [[f, *[v.get(f) or "—" for v in vals]] for f in fields]
    delays = [payment_delay(v) for v in vals]
    if any(x is not None for x in delays):
        rows.append(["délai de paiement (jours, calculé)", *[str(x) if x is not None else "—" for x in delays]])
    amounts = [to_number(v.get("montant_ttc")) for v in vals]
    known = [(a, d) for a, d in zip(amounts, docs, strict=True) if a is not None]
    summary = {}
    if len(known) >= 2:
        hi, lo = max(known, key=lambda x: x[0]), min(known, key=lambda x: x[0])
        summary = {"max": {"document": hi[1].filename, "amount": hi[0]}, "min": {"document": lo[1].filename,
                   "amount": lo[0]}, "ecart": round(hi[0] - lo[0], 2)}  # fmt: skip
    return {
        "columns": ["Champ", *[d.filename for d in docs]],
        "rows": rows,
        "validated": [d.status in flt.VALIDATED for d in docs],
        "summary": summary,
    }


def supplier_delays(db: Session, tid: int, plan: Plan, today: dt.date | None = None) -> dict:
    """Délais de paiement par fournisseur (moyenne et maximum en jours), du plus long au plus court."""
    today = today or dt.date.today()
    plan_inv = Plan(**{**plan.__dict__, "doc_types": ["facture"]})
    by: dict[str, dict] = {}
    for d in select(db, tid, plan_inv, today):
        v = flt.values(d)
        name = v.get("fournisseur")
        days = payment_delay(v)
        if not name:
            continue
        s = by.setdefault(name, {"supplier": name, "delays": [], "conditions": set(), "invoices": 0})
        s["invoices"] += 1
        if days is not None:
            s["delays"].append(days)
        cond = v.get("conditions_de_reglement") or v.get("conditions_de_paiement")
        if cond:
            s["conditions"].add(cond[:80])
    rows = []
    for s in by.values():
        ds = s["delays"]
        rows.append([s["supplier"], str(s["invoices"]), str(round(sum(ds) / len(ds))) if ds else "—",
                     str(max(ds)) if ds else "—", "; ".join(sorted(s["conditions"])) or "—"])  # fmt: skip
    rows.sort(key=lambda r: -(int(r[3]) if r[3] != "—" else -1))
    return {
        "columns": ["Fournisseur", "Factures", "Délai moyen (jours)", "Délai maximum (jours)", "Conditions lues"],
        "rows": rows,
        "measured": sum(1 for s in by.values() if s["delays"]),
    }
