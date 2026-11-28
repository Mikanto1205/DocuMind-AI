import re

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.features.anomalies import fraud_ml as fraud_ml_service
from app.features.anomalies.models import Anomaly
from app.features.anomalies.reconcile import field_value, reconcile, related_documents
from app.features.documents.models import Document, ExtractionField
from app.features.extraction.doctypes import statement_issues
from app.features.rules.models import BusinessRule
from app.features.rules.service import evaluate, parse_date, to_number

WEIGHTS = {
    "doublon": 40,
    "fraude": 45,
    "montant_anormal": 25,
    "reconciliation": 15,
    "incoherence": 10,
    "champ_manquant": 5,
    "document_incomplet": 0,
    "extraction_vide": 0,
}  # défauts de complétude, pas des indices de fraude
BURST = 3


def _iban(v) -> str:
    return re.sub(r"\s", "", v or "").upper()


def _amt(n: float) -> str:
    return f"{n:,.0f}".replace(",", " ")


def fraud_score(anomalies) -> int:
    score = 0
    for a in anomalies:
        if a.resolved:
            continue
        w = WEIGHTS.get(a.kind, 5)
        score += w if a.severity == "haute" else int(w * 0.6) if a.severity == "moyenne" else w // 3
    return min(100, score)


def _statement_duplicates(db: Session, doc: Document) -> list[dict]:
    start, end = (field_value(doc, "date_debut") or "").strip(), (field_value(doc, "date_fin") or "").strip()
    iban = _iban(field_value(doc, "iban"))
    if not (start and end and iban):
        return []
    others = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .join(ExtractionField, ExtractionField.document_id == Document.id)
        .filter(
            Document.id != doc.id,
            Document.tenant_id == doc.tenant_id,
            Document.doc_type == "releve_bancaire",
            Document.status != "rejete",
            ExtractionField.name == "date_debut",
            ExtractionField.value == start,
        )
        .all()
    )
    out = []
    for o in others:
        if (field_value(o, "date_fin") or "").strip() == end and _iban(field_value(o, "iban")) == iban:
            out.append(
                {
                    "kind": "doublon",
                    "severity": "moyenne",
                    "related": o.id,
                    "message": f"Relevé du même compte pour la même période ({start} → {end}) déjà importé "
                    f"(« {o.filename} »). Proposition : rejeter le doublon.",
                }
            )
            break
    return out


def detect(db: Session, doc: Document) -> list[dict]:
    out: list[dict] = []
    seen: set[int] = set()

    same_file = (
        db.query(Document)
        .filter(Document.tenant_id == doc.tenant_id, Document.sha256 == doc.sha256, Document.id != doc.id)
        .first()
    )
    if same_file:
        seen.add(same_file.id)
        out.append(
            {
                "kind": "doublon",
                "severity": "haute",
                "related": same_file.id,
                "message": f"Fichier identique à « {same_file.filename} », déjà importé.",
            }
        )

    if doc.doc_type == "releve_bancaire":
        out.extend(statement_issues(doc))
        out.extend(_statement_duplicates(db, doc))
    if doc.doc_type != "facture":
        return out

    supplier = (field_value(doc, "fournisseur") or "").strip().lower()
    number = (field_value(doc, "numero_facture") or "").strip().lower()

    if supplier and number:
        candidates = (
            db.query(Document)
            .join(ExtractionField, ExtractionField.document_id == Document.id)
            .filter(
                Document.id != doc.id,
                Document.tenant_id == doc.tenant_id,
                Document.doc_type == "facture",
                Document.status != "rejete",
                ExtractionField.name == "numero_facture",
                func.lower(func.trim(ExtractionField.value)) == number,
            )
            .all()
        )
        for other in candidates:
            if other.id in seen:
                continue
            if (field_value(other, "fournisseur") or "").strip().lower() == supplier:
                seen.add(other.id)
                out.append(
                    {
                        "kind": "doublon",
                        "severity": "haute",
                        "related": other.id,
                        "message": f"Document similaire trouvé : même fournisseur et même numéro "
                        f"({field_value(other, 'numero_facture')}) — « {other.filename} ».",
                    }
                )

    if supplier:
        siblings = (
            db.query(Document)
            .options(selectinload(Document.fields))
            .join(ExtractionField, ExtractionField.document_id == Document.id)
            .filter(
                Document.id != doc.id,
                Document.tenant_id == doc.tenant_id,
                Document.doc_type == "facture",
                Document.status != "rejete",
                ExtractionField.name == "fournisseur",
                func.lower(func.trim(ExtractionField.value)) == supplier,
            )
            .all()
        )
        history = [d for d in siblings if d.status in ("valide", "integre")]
        ttc = to_number(field_value(doc, "montant_ttc"))
        amounts = [a for a in (to_number(field_value(d, "montant_ttc")) for d in history) if a]
        if ttc and len(amounts) >= 2:
            avg = sum(amounts) / len(amounts)
            if ttc > avg * 2.5:
                out.append(
                    {
                        "kind": "montant_anormal",
                        "severity": "haute",
                        "related": None,
                        "message": f"Le montant TTC ({_amt(ttc)}) est inhabituel pour ce fournisseur "
                        f"(historique moyen : {_amt(avg)}).",
                    }
                )
        iban = _iban(field_value(doc, "iban"))
        known = {_iban(field_value(d, "iban")) for d in history} - {""}
        if iban and known and iban not in known:
            out.append(
                {
                    "kind": "fraude",
                    "severity": "haute",
                    "related": None,
                    "message": f"RIB modifié : l'IBAN {iban} diffère de celui des factures déjà validées "
                    f"de ce fournisseur ({', '.join(sorted(known))}). "
                    "Proposition : confirmer par téléphone auprès du fournisseur avant tout paiement.",
                }
            )

        issued = parse_date(field_value(doc, "date_emission"))
        if ttc and issued:
            for other in siblings:
                if other.id in seen:
                    continue
                o_ttc = to_number(field_value(other, "montant_ttc"))
                o_date = parse_date(field_value(other, "date_emission"))
                o_num = (field_value(other, "numero_facture") or "").strip().lower()
                if (
                    o_ttc
                    and o_date
                    and o_num != number
                    and abs(o_ttc - ttc) < 0.5
                    and abs((o_date - issued).days) <= 14
                ):
                    seen.add(other.id)
                    out.append(
                        {
                            "kind": "doublon",
                            "severity": "moyenne",
                            "related": other.id,
                            "message": f"Même montant ({_amt(ttc)}) que la facture "
                            f"« {field_value(other, 'numero_facture')} » "
                            f"(« {other.filename} ») du même fournisseur, à moins de 14 jours, avec un "
                            "numéro différent. Proposition : vérifier qu'il ne s'agit pas d'une refacturation.",
                        }
                    )
        if issued:
            close = []
            for other in siblings:
                o_date = parse_date(field_value(other, "date_emission"))
                if o_date and abs((o_date - issued).days) <= 7:
                    close.append(other)
            if len(close) + 1 >= BURST:
                out.append(
                    {
                        "kind": "fraude",
                        "severity": "moyenne",
                        "related": close[0].id,
                        "message": f"{len(close) + 1} factures de ce fournisseur datées à ±7 jours : schéma de "
                        "facturation inhabituel. Proposition : vérifier qu'elles correspondent à des "
                        "commandes distinctes.",
                    }
                )

    # Fraude ML
    ml = fraud_ml_service.score(db, doc)
    if ml["score"] >= settings.FRAUD_ML_THRESHOLD:
        out.append(
            {
                "kind": "fraude",
                "severity": "haute",
                "related": None,
                "message": f"Anomalie détectée par le modèle ML (score {ml['score']:.2f}, méthode {ml['method']}). "
                "Proposition : vérifier le fournisseur, le montant et le RIB avant paiement.",
            }
        )
    return out


def update_scores(db: Session, doc: Document) -> None:
    """Score de fraude et score de confiance d'après les anomalies non résolues (après détection, résolution
    ou réouverture d'une anomalie)."""
    doc.fraud_score = fraud_score(doc.anomalies)
    # Score de confiance : monte quand les anomalies baissent et les champs sont vérifiés
    penalty = sum({"haute": 0.30, "moyenne": 0.15}.get(a.severity, 0.05) for a in doc.anomalies if not a.resolved)
    penalty += min(0.20, sum(1 for f in doc.fields if f.status == "a_verifier") * 0.05)
    doc.confidence_score = round(max(0.0, min(1.0, 1.0 - penalty)), 4)
    db.flush()


def refresh_anomalies(db: Session, doc: Document, cascade: bool = True) -> None:
    resolved = {(a.kind, a.message) for a in doc.anomalies if a.resolved}
    for a in list(doc.anomalies):
        if not a.resolved:
            db.delete(a)
    db.flush()
    db.expire(doc, ["anomalies"])

    values = {f.name: f.value for f in doc.fields}
    rules = db.query(BusinessRule).filter(BusinessRule.tenant_id == doc.tenant_id, BusinessRule.active.is_(True)).all()
    # Suggestions acceptées « pour ce document seulement » : contrôlées ici, jamais enregistrées comme règles
    from app.features.rules.suggestions import punctual_rules

    rules = [*rules, *punctual_rules(db, doc)]
    for issue in evaluate(doc.doc_type, values, rules) + detect(db, doc) + reconcile(db, doc):
        if (issue["kind"], issue["message"]) in resolved:
            continue
        db.add(
            Anomaly(
                tenant_id=doc.tenant_id,
                document_id=doc.id,
                kind=issue["kind"],
                severity=issue["severity"],
                message=issue["message"],
                related_document_id=issue.get("related"),
            )
        )
    db.flush()
    db.expire(doc, ["anomalies"])
    update_scores(db, doc)

    if cascade:
        for other in related_documents(db, doc):
            if other.status == "a_valider":
                refresh_anomalies(db, other, cascade=False)
