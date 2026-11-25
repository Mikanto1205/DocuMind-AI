"""Rapport d'évaluation : qualité des extractions mesurée sur les documents validés.

La vérité terrain est la valeur validée par un opérateur : un champ est juste s'il a été validé sans correction.
Toutes les valeurs viennent de la base ; une mesure impossible (pas de données, pas de période précédente) vaut None
et s'affiche « non disponible », jamais une valeur par défaut. Les évolutions comparent toujours deux périodes de
même durée : la période choisie et celle qui la précède immédiatement.
"""

import datetime as dt
from collections import Counter, defaultdict

from sqlalchemy import func  # type: ignore
from sqlalchemy.orm import Session, selectinload  # type: ignore

from app.core.tenant_context import require_tenant
from app.features.documents.models import Document
from app.features.insights.learning import DONE, evaluated_fields
from app.features.quality.service import NUMERIC

MAX_DAYS = 366
AMOUNT_FIELDS = NUMERIC - {"quantite"}
CRITICAL_BELOW = 80.0  # précision sous laquelle un champ est critique
WATCH_BELOW = 95.0  # précision sous laquelle un champ est à surveiller
TREND_STEP = 1.0  # écart en points à partir duquel un champ progresse ou recule


# ------------------------------------------------------------------ fenêtres de temps et filtres


def window(
    days: int, start_date: str | None = None, end_date: str | None = None
) -> tuple[dt.datetime, dt.datetime, dt.datetime]:
    """(début de la période précédente, début, fin) : la période précédente a la même durée que la période choisie."""
    if start_date and end_date:
        try:
            start = dt.datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=dt.UTC)
            end = dt.datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=dt.UTC) + dt.timedelta(days=1)
        except ValueError as exc:
            raise ValueError("Dates invalides : format attendu AAAA-MM-JJ") from exc
        if end <= start:
            raise ValueError("La date de fin doit suivre la date de début")
        if (end - start).days > MAX_DAYS:
            raise ValueError(f"Période limitée à {MAX_DAYS} jours")
    else:
        end = dt.datetime.now(dt.UTC)
        start = end - dt.timedelta(days=days)
    return start - (end - start), start, end


def is_date_field(name: str) -> bool:
    return "date" in name or name == "echeance"


def _bucket(day: dt.date, granularity: str) -> dt.date:
    if granularity == "jour":
        return day
    if granularity == "semaine":
        return day - dt.timedelta(days=day.weekday())
    return day.replace(day=1)


def _granularity(start: dt.datetime, end: dt.datetime) -> str:
    span = (end - start).days
    return "jour" if span <= 14 else "semaine" if span <= 120 else "mois"


# ------------------------------------------------------------------ mesures


def _rate(part: int, total: int) -> float | None:
    return round(100 * part / total, 1) if total else None


def _points(current: float | None, previous: float | None) -> float | None:
    """Évolution en points de pourcentage ; None si l'une des deux périodes n'a pas de mesure."""
    return None if current is None or previous is None else round(current - previous, 1)


def is_correct(doc: Document) -> bool:
    """Critère explicite d'un document correct : validé par un opérateur sans qu'aucun champ soit corrigé."""
    return not doc.had_corrections and not any(f.status == "corrige" for f in doc.fields)


def measure(docs: list[Document]) -> dict:
    """Mesures de qualité d'un ensemble de documents validés. Un document est évaluable s'il a au moins un champ
    évalué (renseigné ou corrigé) : sans champ, il n'y a rien à comparer à la vérité terrain."""
    evaluable = [d for d in docs if evaluated_fields(d.fields)]
    fields = [f for d in evaluable for f in evaluated_fields(d.fields)]
    errors = sum(1 for f in fields if f.status == "corrige")

    def subset(keep) -> float | None:
        sel = [f for f in fields if keep(f.name)]
        return _rate(sum(1 for f in sel if f.status != "corrige"), len(sel))

    return {
        "documents": len(evaluable),
        "valeurs": len(fields),
        "erreurs": errors,
        "precision": _rate(len(fields) - errors, len(fields)),
        "taux_erreur": _rate(errors, len(fields)),
        "documents_corrects": sum(1 for d in evaluable if is_correct(d)),
        "taux_corrects": _rate(sum(1 for d in evaluable if is_correct(d)), len(evaluable)),
        "precision_dates": subset(is_date_field),
        "precision_montants": subset(lambda n: n in AMOUNT_FIELDS),
    }


def field_status(precision: float | None, evolution: float | None) -> str:
    """critique < 80 % ; en amélioration si la précision progresse d'au moins 1 point ; à surveiller sous 95 % ou
    en recul d'au moins 1 point ; stable sinon."""
    if precision is None:
        return "stable"
    if precision < CRITICAL_BELOW:
        return "critique"
    if evolution is not None and evolution >= TREND_STEP:
        return "amelioration"
    if precision < WATCH_BELOW or (evolution is not None and evolution <= -TREND_STEP):
        return "surveiller"
    return "stable"


# ------------------------------------------------------------------ chargement


def _validated(db: Session, tid: int, since: dt.datetime, until: dt.datetime, doc_type: str | None) -> list[Document]:
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(DONE),
            Document.validated_at.isnot(None),
            Document.validated_at >= since,
            Document.validated_at < until,
        )
    )
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    return q.all()


def _processed(db: Session, tid: int, start: dt.datetime, end: dt.datetime, doc_type: str | None) -> int:
    """Documents traités sur la période (importés et passés par l'extraction), évaluables ou non."""
    q = db.query(func.count(Document.id)).filter(
        Document.tenant_id == tid,
        Document.created_at >= start,
        Document.created_at < end,
        Document.status.notin_(("uploaded", "processing")),
    )
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    return q.scalar() or 0


def filter_options(db: Session, tid: int) -> dict:
    """Types proposés dans le filtre : seulement ceux qui ont des documents validés. Aucun nom de moteur ou de
    modèle n'est exposé : le rapport agrège tous les moteurs d'extraction."""
    rows = (
        db.query(Document.doc_type, Document.doc_type_label, func.count(Document.id))
        .filter(Document.tenant_id == tid, Document.status.in_(DONE))
        .group_by(Document.doc_type, Document.doc_type_label)
        .all()
    )
    types: dict[str, dict] = {}
    for t, label, n in rows:
        entry = types.setdefault(t, {"doc_type": t, "label": label, "documents": 0})
        entry["documents"] += n
        entry["label"] = entry["label"] or label
    return {"types": sorted(types.values(), key=lambda r: -r["documents"])}


# ------------------------------------------------------------------ rapport


def _trend(docs: list[Document], start: dt.datetime, end: dt.datetime) -> dict:
    granularity = _granularity(start, end)
    buckets: dict[dt.date, list[Document]] = defaultdict(list)
    for d in docs:
        buckets[_bucket(d.validated_at.date(), granularity)].append(d)
    points = []
    for day in sorted(buckets):
        m = measure(buckets[day])
        if m["documents"]:
            points.append({"debut": day.isoformat(), **{k: m[k] for k in ("precision", "taux_corrects", "documents")}})
    return {"granularite": granularity, "points": points}


def _fields(current: list[Document], previous: list[Document]) -> list[dict]:
    def group(docs):
        out: dict[tuple[str, str], list] = defaultdict(list)
        for d in docs:
            for f in evaluated_fields(d.fields):
                out[(d.doc_type, f.name)].append(f)
        return out

    cur, prev = group(current), group(previous)
    labels = {d.doc_type: d.doc_type_label for d in current if d.doc_type_label}
    rows = []
    for (doc_type, name), fs in cur.items():
        errors = sum(1 for f in fs if f.status == "corrige")
        precision = _rate(len(fs) - errors, len(fs))
        before = prev.get((doc_type, name))
        prev_precision = _rate(sum(1 for f in before if f.status != "corrige"), len(before)) if before else None
        evolution = _points(precision, prev_precision)
        rows.append(
            {
                "champ": name,
                "doc_type": doc_type,
                "type_label": labels.get(doc_type),
                "valeurs": len(fs),
                "documents": len({f.document_id for f in fs}),
                "erreurs": errors,
                "precision": precision,
                "precision_precedente": prev_precision,
                "evolution": evolution,
                "statut": field_status(precision, evolution),
            }
        )
    return sorted(rows, key=lambda r: (-r["erreurs"], r["precision"] if r["precision"] is not None else 100))


def report(
    db: Session,
    days: int = 30,
    start_date: str | None = None,
    end_date: str | None = None,
    doc_type: str | None = None,
) -> dict:
    tid = require_tenant()
    prev_start, start, end = window(days, start_date, end_date)
    docs = _validated(db, tid, prev_start, end, doc_type)
    current = [d for d in docs if d.validated_at >= start]
    previous = [d for d in docs if d.validated_at < start]
    cur, prev = measure(current), measure(previous)

    by_type = []
    volume = Counter(d.doc_type for d in current)
    types = sorted(volume, key=lambda t: (-volume[t], t))  # les types les plus représentés d'abord
    for t in types:
        m = measure([d for d in current if d.doc_type == t])
        if m["documents"]:
            label = next((d.doc_type_label for d in current if d.doc_type == t and d.doc_type_label), None)
            pm = measure([d for d in previous if d.doc_type == t])
            by_type.append({"doc_type": t, "label": label, **m, "evolution": _points(m["precision"], pm["precision"])})

    return {
        "periode": {"debut": start.isoformat(), "fin": end.isoformat(), "debut_precedente": prev_start.isoformat()},
        "filtres": filter_options(db, tid),
        "indicateurs": {
            "precision": {
                "valeur": cur["precision"],
                "precedente": prev["precision"],
                "evolution": _points(cur["precision"], prev["precision"]),
            },
            "taux_corrects": {
                "valeur": cur["taux_corrects"],
                "precedente": prev["taux_corrects"],
                "evolution": _points(cur["taux_corrects"], prev["taux_corrects"]),
            },
            "taux_erreur": {
                "valeur": cur["taux_erreur"],
                "precedente": prev["taux_erreur"],
                "evolution": _points(cur["taux_erreur"], prev["taux_erreur"]),
            },
            "documents": {
                "valeur": cur["documents"],
                "valides": len(current),
                "valeurs": cur["valeurs"],
                "traites": _processed(db, tid, start, end, doc_type),
            },
        },
        "evolution": _trend(current, start, end),
        "par_type": by_type,
        "champs": _fields(current, previous),
    }


def field_detail(
    db: Session,
    name: str,
    days: int = 30,
    start_date: str | None = None,
    end_date: str | None = None,
    doc_type: str | None = None,
) -> dict:
    """Détail d'un champ sur la période : valeurs justes et corrigées, nature des erreurs, évolution, types."""
    tid = require_tenant()
    prev_start, start, end = window(days, start_date, end_date)
    docs = _validated(db, tid, prev_start, end, doc_type)
    current = [d for d in docs if d.validated_at >= start]
    previous = [d for d in docs if d.validated_at < start]

    def values(ds):
        return [(d, f) for d in ds for f in evaluated_fields(d.fields) if f.name == name]

    cur, prev = values(current), values(previous)
    errors = [f for _, f in cur if f.status == "corrige"]
    precision = _rate(len(cur) - len(errors), len(cur))
    prev_precision = _rate(sum(1 for _, f in prev if f.status != "corrige"), len(prev))

    # Nature de l'erreur, d'après la valeur extraite (original_value) et la valeur validée
    kinds: Counter = Counter()
    for f in errors:
        extracted, validated = (f.original_value or "").strip(), (f.value or "").strip()
        kinds["manquante" if not extracted else "supprimee" if not validated else "differente"] += 1

    granularity = _granularity(start, end)
    buckets: dict[dt.date, list] = defaultdict(list)
    for d, f in cur:
        buckets[_bucket(d.validated_at.date(), granularity)].append(f)
    series = [
        {
            "debut": day.isoformat(),
            "precision": _rate(sum(1 for f in fs if f.status != "corrige"), len(fs)),
            "valeurs": len(fs),
        }
        for day, fs in sorted(buckets.items())
    ]

    by_type: dict[str, list] = defaultdict(list)
    labels: dict[str, str | None] = {}
    for d, f in cur:
        by_type[d.doc_type].append(f)
        labels[d.doc_type] = labels.get(d.doc_type) or d.doc_type_label
    evolution = _points(precision, prev_precision)
    return {
        "champ": name,
        "documents": len({d.id for d, _ in cur}),
        "valeurs": len(cur),
        "correctes": len(cur) - len(errors),
        "incorrectes": len(errors),
        "precision": precision,
        "precision_precedente": prev_precision,
        "evolution": evolution,
        "statut": field_status(precision, evolution),
        "granularite": granularity,
        "serie": series,
        "repartition_erreurs": [
            {"cle": k, "label": label, "nombre": kinds[k]}
            for k, label in (
                ("differente", "Valeur différente corrigée"),
                ("manquante", "Valeur non trouvée, saisie par l'opérateur"),
                ("supprimee", "Valeur extraite à tort, supprimée"),
            )
        ],
        "types": [
            {
                "doc_type": t,
                "label": labels[t],
                "valeurs": len(fs),
                "erreurs": sum(1 for f in fs if f.status == "corrige"),
                "precision": _rate(sum(1 for f in fs if f.status != "corrige"), len(fs)),
            }
            for t, fs in sorted(by_type.items(), key=lambda kv: -len(kv[1]))
        ],
    }
