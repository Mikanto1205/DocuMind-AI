"""Mapping ERP : validation des correspondances et transformation des données d'un document.

Une ligne de mapping : {"target": champ de l'ERP, "source": champ DocuMind, "type", "required", "label"}.
- check_rows : erreurs (bloquent l'enregistrement) et avertissements (signalés, non bloquants) ;
- transform  : valeurs converties au format attendu (nombre, date ISO, code devise…), erreurs par champ
  (obligatoire absent, valeur au mauvais format). Aucun envoi n'a lieu si une erreur subsiste."""

import re

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.features.documents.models import Document, ExtractionField
from app.features.extraction import aliases as alias_service
from app.features.integrations import erp_schemas
from app.features.integrations.mapping import ALIASES as TARGET_ALIASES
from app.features.rules.service import parse_date, to_number

TARGET_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]{0,79}$")
MAX_ROWS = 60
CURRENCIES = {
    "ar": "MGA", "ariary": "MGA", "mga": "MGA", "fmg": "MGA",
    "€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR",
    "$": "USD", "usd": "USD", "us$": "USD", "dollar": "USD", "dollars": "USD",
    "£": "GBP", "gbp": "GBP", "chf": "CHF", "fcfa": "XOF", "cfa": "XOF", "xof": "XOF", "xaf": "XAF",
}  # fmt: skip
NUMERIC_SOURCES = {"montant_ht", "tva", "montant_ttc", "montant", "quantite", "prix_unitaire", "solde_initial",
                   "solde_final", "total_debits", "total_credits"}  # fmt: skip
DATE_SOURCES = {"date_emission", "date", "echeance", "date_debut", "date_fin"}


def source_kind(source: str | None) -> str | None:
    if source in NUMERIC_SOURCES:
        return "nombre"
    if source in DATE_SOURCES:
        return "date"
    if source == "devise":
        return "devise"
    return None


def available_sources(db: Session, tid: int, doc_type: str | None = None) -> list[dict]:
    """Champs proposés comme source : champs standards du type de document (et communs), puis noms réellement
    présents dans les documents validés de ce type (avec leur nombre d'occurrences)."""
    q = (
        db.query(ExtractionField.name, func.count(ExtractionField.id))
        .join(Document, Document.id == ExtractionField.document_id)
        .filter(ExtractionField.tenant_id == tid, Document.status.in_(("valide", "integre")))
    )
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    seen = dict(q.group_by(ExtractionField.name).all())
    standard = alias_service.CANON.get(doc_type or "", sorted(alias_service.ALL))
    out = [{"name": n, "standard": True, "count": seen.get(n, 0)} for n in standard]
    out += [
        {"name": n, "standard": n in alias_service.ALL, "count": c}
        for n, c in sorted(seen.items(), key=lambda x: (-x[1], x[0]))
        if n not in standard
    ]
    return out


def known_sources(db: Session, tid: int) -> set[str]:
    names = {n for (n,) in db.query(ExtractionField.name).filter(ExtractionField.tenant_id == tid).distinct()}
    return names | alias_service.ALL


def normalize_rows(erp: str, rows) -> list[dict]:
    """Lignes nettoyées ; pour Odoo/Dolibarr, type, obligation et libellé viennent du schéma du connecteur."""
    sch = erp_schemas.schema(erp)
    out = []
    for r in rows or []:
        if hasattr(r, "model_dump"):  # ligne reçue par l'API (schéma Pydantic)
            r = r.model_dump()
        if not isinstance(r, dict):
            continue
        target = str(r.get("target") or "").strip()
        source = (str(r.get("source") or "").strip() or None) if r.get("source") is not None else None
        base = sch.get(target)
        out.append(
            {
                "target": target,
                "source": source,
                "type": base["type"] if base else (r.get("type") if r.get("type") in erp_schemas.TYPES else "texte"),
                "required": base["required"] if base else bool(r.get("required")),
                "label": base["label"] if base else str(r.get("label") or "")[:200],
            }
        )
    return out


def check_rows(erp: str, rows: list[dict], sources: set[str]) -> tuple[list[str], list[str]]:
    """(erreurs, avertissements). Erreur : cible invalide ou en double, cible inconnue du connecteur, champ
    obligatoire sans source, source inexistante. Avertissement : association douteuse (types, noms)."""
    errors, warnings = [], []
    if erp not in erp_schemas.ERPS:
        return [f"Système inconnu : {erp}."], []
    if not rows:
        errors.append("Le mapping ne contient aucune correspondance.")
    if len(rows) > MAX_ROWS:
        errors.append(f"Trop de correspondances (maximum {MAX_ROWS}).")
    sch = erp_schemas.schema(erp)
    seen: set[str] = set()
    for r in rows:
        t, s = r["target"], r["source"]
        if not TARGET_RE.match(t):
            errors.append(f"Nom de champ ERP invalide : « {t} » (lettres, chiffres, _ . -).")
            continue
        if t in seen:
            errors.append(f"Champ ERP en double : « {t} ».")
        seen.add(t)
        if sch and t not in sch:
            errors.append(
                f"« {t} » n'est pas un champ pris en charge par le connecteur {erp_schemas.ERPS[erp]['label']}."
            )
        if s and s not in sources:
            errors.append(f"Champ source inconnu : « {s} » (pour « {t} »).")
        if r["required"] and not s:
            errors.append(f"« {t} » est obligatoire : choisissez le champ DocuMind qui l'alimente.")
        if not s:
            continue
        kind = source_kind(s)
        if r["type"] in ("nombre", "date", "devise") and kind and kind != r["type"]:
            warnings.append(
                f"« {t} » attend un type {erp_schemas.TYPES[r['type']].lower()} mais « {s} » est de type {kind}."
            )
        if r["type"] in ("nombre", "date") and kind is None and s in alias_service.ALL:
            warnings.append(f"« {t} » attend un type {erp_schemas.TYPES[r['type']].lower()} : « {s} » n'en est pas un.")
        if not sch:  # schéma libre : le nom de la cible suggère-t-il un autre champ ?
            k = alias_service.key(t)
            expected = k if k in alias_service.ALL else TARGET_ALIASES.get(k)
            if expected and expected != s and not (expected == "date_emission" and s == "date"):
                warnings.append(f"« {t} » correspond normalement à « {expected} », pas à « {s} ».")
    for t, spec in sch.items():
        if spec["required"] and t not in seen:
            errors.append(f"Champ obligatoire manquant pour {erp_schemas.ERPS[erp]['label']} : « {t} ».")
    return errors, warnings


def convert(value: str, kind: str):
    """Valeur convertie, ou ValueError avec un message compréhensible."""
    v = str(value).strip()
    if kind == "nombre":
        n = to_number(v)
        if n is None:
            raise ValueError(f"« {v} » n'est pas un nombre")
        return int(n) if float(n).is_integer() else round(float(n), 2)
    if kind == "date":
        d = parse_date(v)
        if d is None:
            raise ValueError(f"« {v} » n'est pas une date reconnue")
        return d.isoformat()
    if kind == "devise":
        code = CURRENCIES.get(v.lower().strip(" ."), v.upper() if re.fullmatch(r"[A-Za-z]{3}", v) else None)
        if not code:
            raise ValueError(f"« {v} » n'est pas une devise reconnue (code ISO attendu, ex. MGA, EUR)")
        return code
    if len(v) > 500:
        raise ValueError("valeur trop longue (500 caractères au plus)")
    return v


def transform(doc: Document, rows: list[dict]) -> dict:
    """Données du document mises au format du mapping. values : {cible: valeur convertie} (champs vides omis)."""
    data = {f.name: f.value for f in doc.fields}
    values, errors, missing = {}, [], []
    for r in rows:
        t, s = r["target"], r["source"]
        if not s:
            continue
        raw = data.get(s)
        if raw is None or str(raw).strip() == "":
            if r["required"]:
                missing.append(t)
                errors.append({"target": t, "source": s, "message": f"champ obligatoire absent du document ({s})"})
            continue
        try:
            values[t] = convert(raw, r["type"])
        except ValueError as exc:
            errors.append({"target": t, "source": s, "message": str(exc)})
    return {"values": values, "errors": errors, "missing": missing}


def legacy_dict(rows: list[dict]) -> dict | None:
    return {r["target"]: r["source"] for r in rows if r["source"]} or None
