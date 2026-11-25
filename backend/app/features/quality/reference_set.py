"""Gestion du jeu de référence : présentation (validation, valideur, statistiques), candidats, modification, export.

L'ajout d'un cas et l'évaluation restent dans quality/service (add_case, start_run).
"""

import csv
import datetime as dt
import io

from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.models import AuditLog
from app.features.documents.models import Document, ExtractionField, ValidationEvent
from app.features.integrations.export import spreadsheet_safe
from app.features.quality.models import ReferenceCase
from app.features.users.models import User

VALIDATED = ("valide", "integre")
REF_ACTIONS = ("quality.reference_add", "quality.reference_remove", "quality.reference_update")


def validations_of(db: Session, tid: int, doc_ids: list[int]) -> dict[int, tuple[dt.datetime, str | None]]:
    """Dernière validation humaine de chaque document : (date, nom du valideur) lus dans l'historique
    du module Validation (ValidationEvent « validation »). Absent = historique indisponible."""
    if not doc_ids:
        return {}
    rows = (
        db.query(ValidationEvent.document_id, ValidationEvent.created_at, User.full_name)
        .outerjoin(User, ValidationEvent.user_id == User.id)
        .filter(
            ValidationEvent.tenant_id == tid,
            ValidationEvent.document_id.in_(doc_ids),
            ValidationEvent.action == "validation",
        )
        .order_by(ValidationEvent.created_at)
        .all()
    )
    return {doc_id: (when, name) for doc_id, when, name in rows}  # la plus récente écrase les précédentes


def _validation(c: ReferenceCase, validations: dict) -> tuple[str | None, str | None]:
    """Date et auteur de la validation du document source (jamais la date d'ajout au jeu)."""
    when, name = validations.get(c.document_id, (None, None))
    if when is None and c.document is not None:
        when = c.document.validated_at  # posée par la même validation ; l'auteur reste alors inconnu
    return (when.isoformat() if when else None), name


def _filter(cases: list[ReferenceCase], search: str | None, doc_type: str | None, days: int | None):
    since = utcnow() - dt.timedelta(days=days) if days else None
    needle = (search or "").strip().lower()
    out = []
    for c in cases:
        when = c.document.validated_at if c.document else None
        if needle and needle not in c.name.lower():
            continue
        if doc_type and c.doc_type != doc_type:
            continue
        if since and (when is None or when < since):
            continue
        out.append(c)
    return out


def _cases(db: Session, tid: int) -> list[ReferenceCase]:
    return (
        db.query(ReferenceCase)
        .options(selectinload(ReferenceCase.document))
        .filter(ReferenceCase.tenant_id == tid)
        .order_by(ReferenceCase.id)
        .all()
    )


def case_out(c: ReferenceCase, validations: dict) -> dict:
    doc = c.document
    validated_at, validated_by = _validation(c, validations)
    return {
        "id": str(c.uuid),
        "name": c.name,
        "doc_type": c.doc_type,
        "doc_type_label": doc.doc_type_label if doc else None,
        "document_id": str(c.document_uuid),
        "doc_status": doc.status if doc else None,
        "fields": len(c.expected),
        "expected": c.expected,
        "validated_at": validated_at,
        "validated_by": validated_by,
        "created_at": c.created_at.isoformat(),
    }


def coverage(db: Session, tid: int, cases: list[ReferenceCase]) -> tuple[int, int]:
    """(champs renseignés, champs attendus) sur l'ensemble du jeu.

    Champs attendus d'un cas = champs du document source (le traitement y ajoute, vides, les champs
    obligatoires ou habituels de son type) ∪ champs de référence du cas.
    Champs renseignés = champs de référence non vides (validés par un humain)."""
    names: dict[int, set[str]] = {}
    if cases:
        rows = (
            db.query(ExtractionField.document_id, ExtractionField.name)
            .filter(
                ExtractionField.tenant_id == tid,
                ExtractionField.document_id.in_([c.document_id for c in cases]),
            )
            .distinct()
        )
        for doc_id, name in rows:
            names.setdefault(doc_id, set()).add(name)
    filled = expected = 0
    for c in cases:
        ref = {k for k, v in c.expected.items() if str(v).strip()}
        filled += len(ref)
        expected += len(names.get(c.document_id, set()) | set(c.expected))
    return filled, expected


def overview(db: Session) -> dict:
    """Cas du jeu et statistiques calculées sur les données réelles du tenant.
    Dernière mise à jour = dernier ajout, retrait ou modification d'un cas (journal d'audit)."""
    tid = require_tenant()
    cases = _cases(db, tid)
    validations = validations_of(db, tid, [c.document_id for c in cases])
    filled, expected = coverage(db, tid, cases)
    last = db.query(func.max(AuditLog.ts)).filter(AuditLog.tenant_id == tid, AuditLog.action.in_(REF_ACTIONS)).scalar()
    if not last and cases:
        last = max(c.created_at for c in cases).isoformat()
    return {
        "cases": [case_out(c, validations) for c in cases],
        "stats": {
            "documents": len(cases),
            "fields": sum(len(c.expected) for c in cases),
            "fields_filled": filled,
            "fields_expected": expected,
            "coverage": round(100 * filled / expected, 1) if expected else None,
            "last_update": last,
        },
    }


def candidates(db: Session) -> list[dict]:
    """Documents validés pouvant entrer dans le jeu : ni déjà présents, ni copie d'un fichier déjà présent
    (même SHA-256), avec au moins un champ validé ; une seule entrée par fichier (validation la plus récente)."""
    tid = require_tenant()
    used = db.query(ReferenceCase.document_id).filter(ReferenceCase.tenant_id == tid)
    used_sha = (
        db.query(Document.sha256)
        .join(ReferenceCase, ReferenceCase.document_id == Document.id)
        .filter(ReferenceCase.tenant_id == tid)
    )
    has_field = (
        db.query(ExtractionField.id)
        .filter(
            ExtractionField.document_id == Document.id,
            ExtractionField.status.in_(["ok", "corrige"]),
            func.length(func.trim(func.coalesce(ExtractionField.value, ""))) > 0,
        )
        .exists()
    )
    docs = (
        db.query(Document)
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(VALIDATED),
            Document.ocr_text.isnot(None),
            Document.doc_type.notin_(["autre", "inconnu"]),
            Document.id.notin_(used),
            Document.sha256.notin_(used_sha),
            has_field,
        )
        .order_by(Document.validated_at.desc().nullslast())
        .limit(200)
        .all()
    )
    seen: set[str] = set()
    out = []
    for d in docs:
        if d.sha256 in seen:
            continue
        seen.add(d.sha256)
        out.append(
            {
                "id": str(d.uuid),
                "filename": d.filename,
                "doc_type": d.doc_type,
                "doc_type_label": d.doc_type_label,
                "status": d.status,
            }
        )
    return out[:100]


def update_values(case: ReferenceCase, values: dict[str, str]) -> list[str]:
    """Remplace les valeurs attendues d'un cas. Seuls les champs déjà présents peuvent être modifiés ;
    une valeur vide retire le champ. Renvoie les noms des champs changés (pour l'audit, sans les valeurs)."""
    unknown = set(values) - set(case.expected)
    if unknown:
        raise ValueError(f"Champ(s) absent(s) de ce cas : {', '.join(sorted(unknown))}")
    new = dict(case.expected)
    for k, v in values.items():
        v = v.strip()
        if v:
            new[k] = v
        else:
            new.pop(k, None)
    if not new:
        raise ValueError("Un cas doit garder au moins un champ de référence")
    changed = sorted(k for k in set(case.expected) | set(new) if case.expected.get(k) != new.get(k))
    case.expected = new  # nouvelle valeur : SQLAlchemy détecte le changement de la colonne JSON
    return changed


def export_csv(db: Session, search: str | None, doc_type: str | None, days: int | None) -> tuple[str, int]:
    """Export CSV lisible (un cas et un champ par ligne), avec les mêmes filtres que le tableau."""
    tid = require_tenant()
    cases = _filter(_cases(db, tid), search, doc_type, days)
    validations = validations_of(db, tid, [c.document_id for c in cases])
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(["document", "type", "date_validation", "valide_par", "champ", "valeur_attendue"])
    for c in cases:
        doc = c.document
        when, who = _validation(c, validations)
        label = (doc.doc_type_label if doc else None) or c.doc_type
        for name, value in c.expected.items():
            w.writerow(
                [
                    spreadsheet_safe(c.name),
                    spreadsheet_safe(label),
                    when or "historique indisponible",
                    spreadsheet_safe(who or "historique indisponible"),
                    spreadsheet_safe(name),
                    spreadsheet_safe(value),
                ]
            )
    return "﻿" + buf.getvalue(), len(cases)
