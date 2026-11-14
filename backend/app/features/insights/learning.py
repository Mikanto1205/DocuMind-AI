"""Apprentissage à partir des corrections : statistiques, suggestions, dérive, évaluation."""

import datetime as dt
import itertools
import math
import re
from collections import Counter, defaultdict

from sqlalchemy import case, func  # type: ignore
from sqlalchemy.orm import Session, selectinload  # type: ignore

from app.core.tenant_context import require_tenant
from app.features.documents.models import Document, ExtractionField
from app.features.rules.models import BusinessRule
from app.features.rules.service import to_number

DONE = ("valide", "integre")


def correction_stats(db: Session) -> list[dict]:
    tid = require_tenant()
    rows = (
        db.query(
            Document.doc_type,
            ExtractionField.name,
            func.count(ExtractionField.id),
            func.sum(case((ExtractionField.status == "corrige", 1), else_=0)),
        )
        .select_from(ExtractionField)
        .join(Document, Document.id == ExtractionField.document_id)
        .filter(Document.tenant_id == tid, ExtractionField.tenant_id == tid, Document.status.in_(DONE))
        .group_by(Document.doc_type, ExtractionField.name)
        .all()
    )
    out = [
        {
            "doc_type": t,
            "field": n,
            "total": total,
            "corrections": int(c or 0),
            "error_rate": round(100 * int(c or 0) / total, 1) if total else 0.0,
        }
        for t, n, total, c in rows
    ]
    return sorted(out, key=lambda r: (-r["corrections"], -r["error_rate"]))


def _cls(c: str) -> str:
    return "D" if c.isdigit() else "U" if c.isupper() else "L" if c.islower() else c


def _shape(v: str) -> str:
    return "".join(k for k, _ in itertools.groupby(v, key=_cls))


def _regex_from(v: str) -> str:
    out = []
    for k, g in itertools.groupby(v, key=_cls):
        n = len(list(g))
        out.append(
            r"\d+" if k == "D" else f"[A-Z]{{{n}}}" if k == "U" else f"[a-z]{{{n}}}" if k == "L" else re.escape(k) * n
        )
    return "".join(out)


def suggest_rules(db: Session) -> list[dict]:
    tid = require_tenant()
    existing = {
        (r.doc_type, r.field, r.operator) for r in db.query(BusinessRule).filter(BusinessRule.tenant_id == tid).all()
    }
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(DONE))
        .all()
    )
    by: dict[tuple, list] = defaultdict(list)
    for d in docs:
        for f in d.fields:
            by[(d.doc_type, f.name)].append(f)
    out: list[dict] = []

    def add(t, name, op, value, sev, label, reason, evidence):
        out.append(
            {
                "key": f"{t}:{name}:{op}",
                "name": label,
                "doc_type": t,
                "field": name,
                "operator": op,
                "value": value,
                "severity": sev,
                "reason": reason,
                "occurrences": evidence,  # documents validés qui justifient la règle
            }
        )

    for (t, name), fs in by.items():
        if t in ("autre", "inconnu"):
            continue
        filled = [f for f in fs if (f.value or "").strip()]
        refilled = [
            f for f in fs if f.status == "corrige" and not (f.original_value or "").strip() and (f.value or "").strip()
        ]
        if len(refilled) >= 3 and (t, name, "required") not in existing:
            add(
                t,
                name,
                "required",
                None,
                "haute",
                f"Champ requis : {name} ({t})",
                f"{len(refilled)} opérateurs ont dû renseigner ce champ laissé vide par l'IA.",
                len(refilled),
            )
        if name.startswith("numero") and len(filled) >= 3 and (t, name, "regex") not in existing:
            shapes = Counter(_shape(f.value.strip()) for f in filled)
            shape, cnt = shapes.most_common(1)[0]
            if cnt >= 3 and cnt / len(filled) >= 0.8:
                sample = next(f.value.strip() for f in filled if _shape(f.value.strip()) == shape)
                add(
                    t,
                    name,
                    "regex",
                    _regex_from(sample),
                    "moyenne",
                    f"Format de {name} ({t})",
                    f"{cnt}/{len(filled)} valeurs validées ont le même format ({shape}).",
                    cnt,
                )
        if name in ("montant_ttc", "montant") and (t, name, "lte") not in existing:
            nums = [n for n in (to_number(f.value) for f in filled) if n]
            if len(nums) >= 5:
                step = 10 ** max(0, len(str(int(max(nums)))) - 2)
                add(
                    t,
                    name,
                    "lte",
                    str(int(math.ceil(max(nums) * 2 / step) * step)),
                    "moyenne",
                    f"Seuil de {name} ({t})",
                    f"Le plus grand montant validé est {max(nums):,.0f} : seuil proposé = 2× ce montant.",
                    len(nums),
                )
    refused = refused_suggestions(db, tid)
    return [s for s in out if s["key"] not in refused]


def drift(db: Session, weeks: int = 8) -> dict:
    tid = require_tenant()
    since = dt.datetime.now(dt.UTC) - dt.timedelta(days=7 * weeks)
    docs = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.created_at >= since, Document.status.in_(["a_valider", *DONE]))
        .all()
    )
    buckets: dict[dt.date, list[Document]] = defaultdict(list)
    for d in docs:
        day = d.created_at.date()
        buckets[day - dt.timedelta(days=day.weekday())].append(d)
    series = []
    for start in sorted(buckets):
        ds = buckets[start]
        confs = [d.global_confidence for d in ds if d.global_confidence is not None]
        fields = [f for d in ds if d.status in DONE for f in d.fields]
        series.append(
            {
                "week": start.isoformat(),
                "docs": len(ds),
                "avg_confidence": round(sum(confs) / len(confs), 2) if confs else None,
                "correction_rate": round(100 * sum(1 for f in fields if f.status == "corrige") / len(fields), 1)
                if fields
                else None,
            }
        )
    alerts: list[str] = []
    conf = [s["avg_confidence"] for s in series if s["avg_confidence"] is not None]
    if len(conf) >= 4 and sum(conf[:-2]) / len(conf[:-2]) - sum(conf[-2:]) / 2 > 0.1:
        alerts.append("Dérive possible : la confiance moyenne des 2 dernières semaines a baissé de plus de 10 points.")
    corr = [s["correction_rate"] for s in series if s["correction_rate"] is not None]
    if len(corr) >= 4 and sum(corr[-2:]) / 2 - sum(corr[:-2]) / len(corr[:-2]) > 15:
        alerts.append("Dérive possible : le taux de correction humaine a augmenté de plus de 15 points.")
    return {"series": series, "alerts": alerts}


def loop_status(db: Session) -> dict:
    """État de la boucle d'apprentissage : version d'exemples en production et prochain déclenchement."""
    from app.core.config import settings
    from app.features.extraction.fewshot import promoted_cutoff
    from app.features.quality.models import ReferenceRun
    from app.features.quality.service import corrections_since_last_learning

    tid = require_tenant()
    last = (
        db.query(ReferenceRun)
        .filter(ReferenceRun.tenant_id == tid, ReferenceRun.mode == "apprentissage")
        .order_by(ReferenceRun.id.desc())
        .first()
    )
    cutoff = promoted_cutoff(db, tid)
    return {
        "enabled": settings.LEARNING_TRIGGER > 0,
        "trigger": settings.LEARNING_TRIGGER,
        "corrections_pending": corrections_since_last_learning(db, tid),
        "promoted_at": cutoff.isoformat() if cutoff else None,
        "last_run": None
        if last is None
        else {
            "id": str(last.uuid),
            "status": last.status,
            "verdict": last.verdict,
            "precision": last.precision,
            "started_at": last.started_at.isoformat(),
            "summary": last.summary,
        },
    }


def evaluation(db: Session) -> dict:
    tid = require_tenant()
    all_docs = db.query(Document).filter(Document.tenant_id == tid).all()
    done = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(DONE))
        .all()
    )

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 2) if vals else None

    def prec(fields):
        return round(100 * (1 - sum(1 for f in fields if f.status == "corrige") / len(fields)), 1) if fields else None

    def auto(ds):
        return round(100 * sum(1 for d in ds if not d.had_corrections) / len(ds), 1) if ds else None

    all_fields = [f for d in done for f in d.fields]
    by_type = []
    for t in sorted({d.doc_type for d in done}):
        ds = [d for d in done if d.doc_type == t]
        by_type.append(
            {
                "doc_type": t,
                "documents": len(ds),
                "precision": prec([f for d in ds for f in d.fields]),
                "automation_rate": auto(ds),
            }
        )
    by_field = []
    names: dict[str, list] = defaultdict(list)
    for f in all_fields:
        names[f.name].append(f)
    for n, fs in names.items():
        by_field.append(
            {
                "field": n,
                "total": len(fs),
                "corrections": sum(1 for f in fs if f.status == "corrige"),
                "precision": prec(fs),
            }
        )
    by_field.sort(key=lambda r: (r["precision"] if r["precision"] is not None else 100, -r["total"]))
    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "documents_total": len(all_docs),
        "validated": len(done),
        "rejected": sum(1 for d in all_docs if d.status == "rejete"),
        "errors": sum(1 for d in all_docs if d.status == "erreur"),
        "automation_rate": auto(done),
        "field_precision": prec(all_fields),
        "avg_processing_seconds": avg([d.processing_seconds for d in all_docs]),
        "avg_ocr_confidence": avg([d.ocr_confidence for d in all_docs]),
        "avg_global_confidence": avg([d.global_confidence for d in all_docs]),
        "by_type": by_type,
        "by_field": by_field[:15],
    }


def allowed_types() -> frozenset[str]:
    from app.features.extraction.llm_guard import allowed_types as guard_types

    return guard_types()


# ============================================================
# Page Apprentissage : indicateurs, progression, connaissances, journal
# Toutes les valeurs sont calculées sur les données de la base ; une variation ou une amélioration qui ne peut
# pas être calculée vaut None (affichée « non calculable »), jamais une valeur par défaut.
# ============================================================

PERIODS = (7, 30, 90)
REFUSED = "suggestion_refusee"
JOURNAL_ACTIONS = {
    "rule.create": ("Règle intégrée", "regles"),
    "rule.toggle": ("Règle activée ou désactivée", "regles"),
    "rule.delete": ("Règle supprimée", "regles"),
    "learning.suggestion_refuse": ("Suggestion de règle refusée", "regles"),
    "quality.reference_add": ("Exemple de référence ajouté", "evaluation"),
    "quality.reference_remove": ("Exemple de référence retiré", "evaluation"),
    "quality.baseline": ("Évaluation définie comme référence", "evaluation"),
    "quality.alias": ("Correspondance de champ apprise", "extraction"),
}


def _window(days: int) -> tuple[dt.datetime, dt.datetime, dt.datetime]:
    end = dt.datetime.now(dt.UTC)
    return end, end - dt.timedelta(days=days), end - dt.timedelta(days=2 * days)


def _variation(current: float | None, previous: float | None) -> float | None:
    """Évolution en % de la période par rapport à la précédente ; None si la précédente est vide."""
    if current is None or not previous:
        return None
    return round(100 * (current - previous) / previous, 1)


def _daily(dates: list[dt.datetime], start: dt.datetime, days: int) -> list[dict]:
    counts = Counter(d.date() for d in dates if d >= start)
    first = start.date()
    return [
        {"date": (first + dt.timedelta(days=i)).isoformat(), "valeur": counts.get(first + dt.timedelta(days=i), 0)}
        for i in range(days + 1)
    ]


def evaluated_fields(fields: list) -> list:
    """Champs qui comptent dans la précision : renseignés, ou corrigés par un opérateur (même vidés)."""
    return [f for f in fields if (f.value or "").strip() or f.status == "corrige"]


def _precision(fields: list) -> float | None:
    """Part des champs validés que personne n'a dû corriger ; None sans champ."""
    filled = evaluated_fields(fields)
    if not filled:
        return None
    return round(100 * sum(1 for f in filled if f.status != "corrige") / len(filled), 1)


def _validated_docs(db: Session, tid: int, since: dt.datetime | None = None) -> list[Document]:
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(Document.tenant_id == tid, Document.status.in_(DONE), Document.validated_at.isnot(None))
    )
    if since is not None:
        q = q.filter(Document.validated_at >= since)
    return q.all()


def _audit_dates(db: Session, tid: int, action: str, since: dt.datetime) -> list[dt.datetime]:
    from app.features.audit.models import AuditLog

    rows = (
        db.query(AuditLog.ts)
        .filter(AuditLog.tenant_id == tid, AuditLog.action == action, AuditLog.ts >= since.isoformat())
        .all()
    )
    return [dt.datetime.fromisoformat(ts) for (ts,) in rows]


def learning_kpis(db: Session, days: int = 30) -> dict:
    """Quatre indicateurs : valeur actuelle, activité de la période, évolution vs période précédente, tendance."""
    from app.features.documents.models import ValidationEvent
    from app.features.extraction.fewshot import promoted_cutoff

    tid = require_tenant()
    end, start, prev_start = _window(days)

    # 1. Corrections : champs corrigés par les opérateurs (chaque correction est datée dans l'historique)
    # (l'historique, pas le statut actuel des champs : un retraitement remet ce statut à zéro)
    events = (
        db.query(ValidationEvent.created_at, ValidationEvent.details)
        .filter(ValidationEvent.tenant_id == tid, ValidationEvent.action == "correction")
        .all()
    )
    per_field = [at for at, details in events for _ in (details or {})]
    corrections_total = len(per_field)
    corr_cur = sum(1 for at in per_field if at >= start)
    corr_prev = sum(1 for at in per_field if prev_start <= at < start)

    # 2. Exemples : documents validés que l'extraction réutilise comme exemples (extraction/fewshot)
    all_done = _validated_docs(db, tid)
    examples = [d for d in all_done if d.doc_type not in ("autre", "inconnu") and d.ocr_text]
    cutoff = promoted_cutoff(db, tid)
    sent = allowed_types()  # un type gardé en local (CV…) n'est jamais montré à Groq, même comme exemple
    integrated = [d for d in examples if d.doc_type in sent and (cutoff is None or d.validated_at <= cutoff)]
    ex_dates = [d.validated_at for d in examples]
    ex_cur = sum(1 for at in ex_dates if at >= start)
    ex_prev = sum(1 for at in ex_dates if prev_start <= at < start)

    # 3. Règles actives (créations datées par le journal d'audit)
    active_rules = (
        db.query(func.count(BusinessRule.id))
        .filter(BusinessRule.tenant_id == tid, BusinessRule.active.is_(True))
        .scalar()
    ) or 0
    rule_dates = _audit_dates(db, tid, "rule.create", prev_start)
    rules_cur = sum(1 for at in rule_dates if at >= start)
    rules_prev = sum(1 for at in rule_dates if at < start)

    # 4. Précision des extractions : documents validés, champ par champ
    cur_docs = [d for d in all_done if d.validated_at >= start]
    prev_docs = [d for d in all_done if prev_start <= d.validated_at < start]
    precision_all = _precision([f for d in all_done for f in d.fields])
    precision_cur = _precision([f for d in cur_docs for f in d.fields])
    precision_prev = _precision([f for d in prev_docs for f in d.fields])
    by_day: dict[dt.date, list] = defaultdict(list)
    for d in cur_docs:
        by_day[d.validated_at.date()].extend(d.fields)
    precision_series = [
        {"date": day.isoformat(), "valeur": _precision(fields)} for day, fields in sorted(by_day.items())
    ]

    return {
        "periode_jours": days,
        "corrections": {
            "valeur": corrections_total,
            "periode": corr_cur,
            "precedente": corr_prev,
            "variation": _variation(corr_cur, corr_prev),
            "serie": _daily([at for at in per_field if at >= start], start, days),
        },
        "exemples": {
            "valeur": len(examples),
            "integres": len(integrated),
            "periode": ex_cur,
            "precedente": ex_prev,
            "variation": _variation(ex_cur, ex_prev),
            "serie": _daily([at for at in ex_dates if at >= start], start, days),
        },
        "regles": {
            "valeur": active_rules,
            "periode": rules_cur,
            "precedente": rules_prev,
            "variation": _variation(rules_cur, rules_prev),
            "serie": _daily([at for at in rule_dates if at >= start], start, days),
        },
        "precision": {
            "valeur": precision_all,
            "periode": precision_cur,
            "precedente": precision_prev,
            # En points : une précision passant de 90 % à 92 % progresse de 2 points
            "variation": round(precision_cur - precision_prev, 1)
            if precision_cur is not None and precision_prev is not None
            else None,
            "serie": precision_series,
        },
    }


def learning_quality_progression(db: Session, days: int = 30) -> dict:
    """Précision réelle des documents validés jour par jour, et évaluations du jeu de référence :
    « sans exemples » (mode complet) = avant apprentissage, « avec exemples » (mode apprentissage) = après."""
    from app.features.quality.models import ReferenceRun

    tid = require_tenant()
    end, start, _ = _window(days)
    by_day: dict[dt.date, list] = defaultdict(list)
    counts: Counter = Counter()
    for d in _validated_docs(db, tid, since=start):
        by_day[d.validated_at.date()].extend(d.fields)
        counts[d.validated_at.date()] += 1
    series = [
        {"date": day.isoformat(), "precision": _precision(fields), "documents": counts[day]}
        for day, fields in sorted(by_day.items())
    ]

    runs = (
        db.query(ReferenceRun)
        .filter(
            ReferenceRun.tenant_id == tid,
            ReferenceRun.status == "done",
            ReferenceRun.precision.isnot(None),
            ReferenceRun.mode.in_(("complet", "apprentissage")),
        )
        .order_by(ReferenceRun.started_at)
        .all()
    )
    evaluations = [
        {
            "date": r.started_at.isoformat(),
            "mode": r.mode,
            "precision": r.precision,
            "verdict": r.verdict,
            "cas": r.total,
        }
        for r in runs
        if r.started_at >= start
    ]
    before = next((r for r in reversed(runs) if r.mode == "complet"), None)
    after = next((r for r in reversed(runs) if r.mode == "apprentissage"), None)
    improvement = round(after.precision - before.precision, 1) if before and after else None
    return {
        "periode_jours": days,
        "series": series,
        "evaluations": evaluations,
        "avant": None if before is None else {"precision": before.precision, "date": before.started_at.isoformat()},
        "apres": None if after is None else {"precision": after.precision, "date": after.started_at.isoformat()},
        # Points de précision gagnés sur le jeu de référence ; None sans les deux évaluations
        "amelioration": improvement,
    }


def learning_knowledge_by_type(db: Session) -> list[dict]:
    """Connaissances par type : exemples réutilisés par l'extraction, dont ceux de la version en production,
    documents corrigés par un opérateur et cas du jeu de référence."""
    from app.features.extraction.fewshot import promoted_cutoff
    from app.features.quality.models import ReferenceCase

    tid = require_tenant()
    cutoff = promoted_cutoff(db, tid)
    sent = allowed_types()
    stats: dict[str, dict] = {}
    for d in _validated_docs(db, tid):
        if not d.ocr_text:
            continue
        row = stats.setdefault(
            d.doc_type,
            {
                "doc_type": d.doc_type,
                "label": d.doc_type_label,
                "exemples": 0,
                "integres": 0,
                "corriges": 0,
                "utilise_par_ia": d.doc_type in sent,  # sinon : traité en local, exemples non transmis
            },
        )
        row["exemples"] += 1
        row["integres"] += d.doc_type in sent and (cutoff is None or d.validated_at <= cutoff)
        row["corriges"] += bool(d.had_corrections)
    cases = dict(
        db.query(ReferenceCase.doc_type, func.count(ReferenceCase.id))
        .filter(ReferenceCase.tenant_id == tid)
        .group_by(ReferenceCase.doc_type)
        .all()
    )
    for row in stats.values():
        row["cas_reference"] = cases.get(row["doc_type"], 0)
    return sorted(stats.values(), key=lambda r: (-r["exemples"], r["doc_type"]))


def refused_suggestions(db: Session, tid: int) -> set[str]:
    from app.features.insights.models import LearningEvent

    rows = (
        db.query(LearningEvent.related_suggestion_key)
        .filter(LearningEvent.tenant_id == tid, LearningEvent.event_type == REFUSED)
        .all()
    )
    return {key for (key,) in rows if key}


def find_suggestion(db: Session, key: str) -> dict | None:
    return next((s for s in suggest_rules(db) if s["key"] == key), None)


def refuse_suggestion(db: Session, user, key: str, reason: str | None) -> dict:
    """Refus mémorisé : la suggestion n'est plus proposée. Rien n'est appliqué aux documents."""
    from app.features.audit.service import log_action
    from app.features.insights.models import LearningEvent

    suggestion = find_suggestion(db, key)
    if suggestion is None:
        raise LookupError(key)
    tid = require_tenant()
    db.add(
        LearningEvent(
            tenant_id=tid,
            event_type=REFUSED,
            title=suggestion["name"][:255],
            domain="regles",
            description=(reason or suggestion["reason"])[:2000],
            origin="suggestion",
            status="refusee",
            related_suggestion_key=key[:255],
            created_by=user.id,
        )
    )
    log_action(db, user.id, "learning.suggestion_refuse", "rule_suggestion", None, {"name": suggestion["name"]})
    db.commit()
    return suggestion


def improvements(db: Session, limit: int = 30) -> list[dict]:
    """Journal des évolutions réelles : décisions sur les règles et le jeu de référence (journal d'audit) et
    évaluations du modèle (jeu de référence). Les améliorations OCR ou de classification ne sont pas encore
    journalisées : elles n'apparaissent pas plutôt que d'être reconstituées."""
    from app.features.audit.models import AuditLog
    from app.features.quality.models import ReferenceRun
    from app.features.users.models import User

    tid = require_tenant()
    labels_mode = {
        "heuristique": "Évaluation sans IA",
        "complet": "Évaluation du modèle",
        "apprentissage": "Évaluation avec exemples",
    }
    names = dict(db.query(User.id, User.full_name).filter(User.tenant_id == tid).all())
    items: list[dict] = []
    entries = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == tid, AuditLog.action.in_(JOURNAL_ACTIONS))
        .order_by(AuditLog.id.desc())
        .limit(limit)
        .all()
    )
    run_ids = [e.entity_id for e in entries if e.action == "quality.baseline" and e.entity_id]
    doc_ids = [e.entity_id for e in entries if e.action.startswith("quality.reference") and e.entity_id]
    run_info = {
        r.id: f"{labels_mode.get(r.mode, r.mode)}" + (f", précision {r.precision} %" if r.precision is not None else "")
        for r in db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.id.in_(run_ids))
    }
    doc_names = dict(
        db.query(Document.id, Document.filename).filter(Document.tenant_id == tid, Document.id.in_(doc_ids)).all()
    )
    for e in entries:
        category, domain = JOURNAL_ACTIONS[e.action]
        details = e.details or {}
        if e.action == "rule.toggle":
            category = "Règle activée" if details.get("active") else "Règle désactivée"
        context = run_info.get(e.entity_id) if e.action == "quality.baseline" else None
        if e.action.startswith("quality.reference"):
            context = doc_names.get(e.entity_id, "document supprimé depuis")
        if e.action == "quality.alias" and details.get("alias"):
            context = f"« {details['alias']} » lu comme « {details.get('canonical')} »"
        if details.get("origine") == "suggestion":
            context = "Ajoutée depuis une suggestion de l'apprentissage"
        items.append(
            {
                "date": e.ts,
                "categorie": category,
                "domaine": domain,
                "titre": details.get("name") or category,
                "description": context,
                "origine": names.get(e.user_id, "Système") if e.user_id else "Système",
                "statut": "refusee" if e.action == "learning.suggestion_refuse" else "appliquee",
            }
        )
    runs = (
        db.query(ReferenceRun)
        .filter(ReferenceRun.tenant_id == tid, ReferenceRun.status.in_(("done", "error")))
        .order_by(ReferenceRun.id.desc())
        .limit(limit)
        .all()
    )
    for r in runs:
        promoted = r.mode == "apprentissage" and r.verdict in ("reference", "ok")
        if r.status == "error":
            title, status = "Évaluation en échec", "echec"
        elif r.mode == "apprentissage":
            title = "Nouveaux exemples mis en production" if promoted else "Nouveaux exemples refusés (régression)"
            status = "appliquee" if promoted else "refusee"
        else:
            title, status = labels_mode.get(r.mode, "Évaluation"), "mesuree"
        precision = f"Précision {r.precision} % sur {r.total} cas de référence" if r.precision is not None else None
        items.append(
            {
                "date": (r.finished_at or r.started_at).isoformat(),
                "categorie": "Amélioration de l'extraction" if r.mode == "apprentissage" else "Évaluation",
                "domaine": "extraction",
                "titre": title + (f" ({r.model})" if r.model else ""),
                "description": precision,
                "origine": names.get(r.created_by, "Système") if r.created_by else "Boucle automatique",
                "statut": status,
            }
        )
    items.sort(key=lambda i: i["date"], reverse=True)
    return items[:limit]
