"""Détail financier d'un document : valeurs extraites, montants, contrôles, anomalies et historique.

Les contrôles sont recalculés à partir des valeurs actuelles (mêmes analyseurs que les règles métier) ; un
contrôle impossible faute de donnée est indiqué « non vérifiable », jamais « réussi »."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.features.documents.models import Document, ValidationEvent
from app.features.finance import classify as fc
from app.features.finance import results
from app.features.rules.service import REQUIRED


def _amt(x: Decimal | None) -> float | None:
    return float(x) if x is not None else None


def _check(label: str, result: str, detail: str) -> dict:
    return {"label": label, "result": result, "detail": detail}


def checks(f: fc.FinDoc) -> list[dict]:
    """Résultat : ok, echec, non_verifiable (donnée absente) ou en_attente (validation humaine)."""
    out = []
    if f.category in ("facture", "avoir"):
        if None in (f.ht, f.tva, f.amount):
            missing = ", ".join(n for n, x in (("HT", f.ht), ("TVA", f.tva), ("TTC", f.amount)) if x is None)
            out.append(_check("HT + TVA = TTC", "non_verifiable", f"Montant(s) absent(s) : {missing}."))
        else:
            gap = f.ht + f.tva - f.amount
            ok = abs(gap) <= 1
            gap_txt = f"{float(gap):,.2f}".replace(",", " ")
            out.append(
                _check(
                    "HT + TVA = TTC", "ok" if ok else "echec", "Montants cohérents." if ok else f"Écart de {gap_txt}."
                )
            )
        label = "Échéance postérieure à l'émission"
        issued = f.date if f.date_source == "document" else None
        if issued and f.due:
            dates = f"Émise le {issued:%d/%m/%Y}, échéance le {f.due:%d/%m/%Y}."
            out.append(_check(label, "ok" if f.due >= issued else "echec", dates))
        else:
            out.append(_check(label, "non_verifiable", "Date d'émission ou d'échéance absente."))
    required = REQUIRED.get(f.doc.doc_type, [])
    if required:
        missing = [n for n in required if not f.values.get(n)]
        detail = f"Manquant(s) : {', '.join(missing)}." if missing else f"{len(required)} champ(s) requis présents."
        out.append(_check("Champs obligatoires présents", "echec" if missing else "ok", detail))
    if f.category != "releve":
        readable = f.amount is not None
        detail = "Montant lu et interprété." if readable else "Aucun montant exploitable."
        out.append(_check("Montant lisible", "ok" if readable else "echec", detail))
        known = f.currency != fc.NO_CURRENCY
        detail = f.currency if known else "Aucune devise lue sur le document."
        out.append(_check("Devise identifiée", "ok" if known else "non_verifiable", detail))
    if f.duplicate:
        out.append(_check("Aucun doublon", "echec", "Signalé en double : montant écarté des totaux."))
    elif any(a.kind == "doublon" for a in f.open_anomalies):
        out.append(_check("Aucun doublon", "echec", "Copie signalée ; son montant est compté une seule fois."))
    else:
        out.append(_check("Aucun doublon", "ok", "Aucun doublon ouvert."))
    done = f.doc.status in fc.VALIDATED
    detail = "Données vérifiées." if done else "En attente de validation."
    out.append(_check("Validé par un humain", "ok" if done else "en_attente", detail))
    return out


def build(db: Session, d: Document) -> dict:
    # Même lecture que le tableau (doublons compris) ; document non traité : lu seul
    f = next((x for x in results.load(db, d.tenant_id) if x.doc.id == d.id), None)
    if f is None:
        f = fc.read(d)
        if f is None:
            return {"financial": False}
        fc.judge(f, [a for a in d.anomalies if not a.resolved])
    events = (
        db.query(ValidationEvent)
        .filter(ValidationEvent.document_id == d.id)
        .order_by(ValidationEvent.created_at.desc())
        .limit(30)
        .all()
    )
    return {
        "financial": True,
        "id": str(d.uuid),
        "filename": d.filename,
        "doc_type": d.doc_type,
        "type_label": f.type_label,
        "category": f.category,
        "direction": f.direction,
        "status": d.status,
        "verdict": f.verdict,
        "reasons": f.reasons,
        "party": f.party,
        "party_role": f.party_role,
        "party_source": f.party_source,
        "amount_source": f.amount_source,
        "amounts": {"ht": _amt(f.ht), "tva": _amt(f.tva), "ttc": _amt(f.amount), "currency": f.currency},
        "date": f.date.isoformat() if f.date else None,
        "date_source": f.date_source,
        "due": f.due.isoformat() if f.due else None,
        "fields": [{"name": k, "value": val} for k, val in f.values.items()],
        "checks": checks(f),
        "anomalies": [
            {
                "id": str(a.uuid),
                "kind": a.kind,
                "family": fc.ANOMALY_FAMILIES[fc.classify_anomaly(a.kind, a.message)],
                "severity": a.severity,
                "message": a.message,
                "resolved": a.resolved,
                "resolution_note": a.resolution_note,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in sorted(d.anomalies, key=lambda a: (a.resolved, a.created_at))
        ],
        "history": [
            {
                "action": e.action,
                "user": e.user.full_name if e.user else None,
                "at": e.created_at.isoformat() if e.created_at else None,
                "fields": sorted(e.details)[:12] if e.action == "correction" and isinstance(e.details, dict) else [],
            }
            for e in events
        ],
    }
