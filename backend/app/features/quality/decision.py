"""Validation avant adoption : configuration en production, configuration candidate, comparaison, décision.

- Production : la configuration IA adoptée (extraction.models.AIConfiguration) ; sans adoption, GROQ_MODEL.
  Sa précision est celle de son évaluation : l'évaluation adoptée, sinon la dernière évaluation terminée du
  modèle actif avec l'IA (« complet » ou « apprentissage »).
- Candidate : une évaluation terminée choisie par l'utilisateur (par défaut la plus récente).
- Comparaison : sur les mêmes cas du jeu de référence et les mêmes champs (intersection), comme le verdict.
- Adoption : réelle (nouvelle configuration active lue par l'extraction, ancienne conservée), auditée.
- Refus : conservé avec son motif ; un apprentissage refusé n'alimente plus les exemples de production.
"""

import csv
import datetime as dt
import io
from collections import defaultdict
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.extraction import ai_config
from app.features.extraction import llm_guard as guard
from app.features.extraction.fewshot import PROMOTED, promoted_cutoff
from app.features.extraction.models import AIConfiguration
from app.features.quality.models import ReferenceCase, ReferenceRun
from app.features.users.models import User

LLM_MODES = ("complet", "apprentissage")
MODE_LABEL = {"heuristique": "Heuristique", "complet": "Complet", "apprentissage": "Apprentissage"}
VERDICT_LABEL = {"reference": "Référence", "ok": "Conforme", "regression": "Régression", "refusee": "Refusée"}
MIN_GAIN = 1.0  # points de précision à partir desquels une amélioration est significative
NO_PAIR = "Résultats insuffisants pour comparer : il faut deux évaluations terminées distinctes."
NO_COMMON = "Aucun champ en commun : le jeu de référence a changé entre les deux évaluations."
HEURISTIC_NOTE = (
    "Une évaluation heuristique mesure les règles locales : elle ne peut pas être adoptée comme configuration IA."
)


# ------------------------------------------------------------------ configurations


def _users(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    return dict(db.query(User.id, User.full_name).filter(User.id.in_(ids)).all()) if ids else {}


def active_config(db: Session, tid: int) -> AIConfiguration | None:
    return (
        db.query(AIConfiguration)
        .filter(AIConfiguration.tenant_id == tid, AIConfiguration.active.is_(True))
        .order_by(AIConfiguration.id.desc())
        .first()
    )


def _active_run_id(db: Session, tid: int) -> int | None:
    cfg = active_config(db, tid)
    return cfg.run_id if cfg else None


def production_run(db: Session, tid: int, exclude_id: int | None = None) -> ReferenceRun | None:
    """Évaluation qui mesure la configuration en production : celle de la configuration adoptée ; sinon
    l'évaluation de référence si elle mesure le modèle actif avec l'IA ; sinon la plus récente de ce modèle.
    `exclude_id` : la candidate examinée ne peut jamais servir de production à sa propre comparaison."""
    cfg = active_config(db, tid)
    if cfg and cfg.run_id:
        run = db.get(ReferenceRun, cfg.run_id)
        if run and run.tenant_id == tid and run.status == "done" and run.id != exclude_id:
            return run
    model = ai_config.active_model(tid)
    base = (
        db.query(ReferenceRun)
        .filter(
            ReferenceRun.tenant_id == tid,
            ReferenceRun.status == "done",
            ReferenceRun.mode.in_(LLM_MODES),
            ReferenceRun.model == model,
            ReferenceRun.precision.isnot(None),
            or_(ReferenceRun.decision.is_(None), ReferenceRun.decision != "refusee"),
        )
        .filter(ReferenceRun.id != (exclude_id or -1))
    )
    reference = base.filter(ReferenceRun.baseline.is_(True)).first()
    if reference:
        return reference
    return base.order_by(ReferenceRun.id.desc()).first()


def _extraction_rules(mode: str | None, cutoff: dt.datetime | None) -> str:
    if mode == "heuristique":
        return "Règles locales seules (expressions régulières, sans IA)"
    if mode == "complet":
        return "IA sans exemples appris + règles locales"
    if cutoff:
        return f"IA + exemples validés jusqu'au {cutoff.astimezone().strftime('%d/%m/%Y %H:%M')}"
    return "IA + tous les exemples validés"


def production_view(db: Session, tid: int) -> dict:
    cfg = active_config(db, tid)
    run = production_run(db, tid)
    cutoff = promoted_cutoff(db, tid)
    users = _users(db, [cfg.adopted_by] if cfg else [])
    return {
        "provider": "Groq",
        "model": ai_config.active_model(tid),
        "source": "adoptee" if cfg else "serveur",
        "prompt_version": ai_config.prompt_version(),
        "extraction_rules": _extraction_rules("apprentissage", cutoff),
        "adopted_at": cfg.adopted_at.isoformat() if cfg else None,
        "adopted_by": users.get(cfg.adopted_by) if cfg else None,
        "previous_model": cfg.previous_model if cfg else None,
        "run": run_out(run) if run else None,
    }


def candidate_view(run: ReferenceRun) -> dict:
    return {
        "provider": "Groq" if run.mode in LLM_MODES else "Aucun (local)",
        "model": run.model,
        "prompt_version": run.prompt_version,
        "extraction_rules": _extraction_rules(run.mode, run.started_at if run.mode == "apprentissage" else None),
        "run": run_out(run),
    }


# ------------------------------------------------------------------ présentation d'une évaluation


def run_out(r: ReferenceRun, users: dict[int, str] | None = None) -> dict:
    out = {
        k: getattr(r, k)
        for k in (
            "mode",
            "model",
            "status",
            "total",
            "done",
            "precision",
            "classification_accuracy",
            "baseline",
            "verdict",
            "summary",
            "error",
            "prompt_version",
            "decision",
            "decision_note",
        )
    }
    out.update(
        id=str(r.uuid),
        started_at=r.started_at.isoformat(),
        finished_at=r.finished_at.isoformat() if r.finished_at else None,
        decided_at=r.decided_at.isoformat() if r.decided_at else None,
        decided_by=(users or {}).get(r.decided_by),
        mode_label=MODE_LABEL.get(r.mode, r.mode),
        verdict_label=VERDICT_LABEL.get(r.verdict or "", r.verdict),
    )
    return out


def run_detail(db: Session, r: ReferenceRun) -> dict:
    """Résultats complets : métriques, cas traités, champs justes / faux, erreurs, régressions vs sa référence."""
    users = _users(db, [r.decided_by])
    cases = []
    ok_total = fields_total = 0
    for c in r.details or []:
        ok = sum(1 for v in c["fields"].values() if v["ok"])
        ok_total += ok
        fields_total += len(c["fields"])
        cases.append(
            {
                "name": c["name"],
                "doc_type": c["doc_type"],
                "predicted_type": c.get("predicted_type"),
                "classification_ok": c.get("predicted_type") == c["doc_type"],
                "error": c.get("error"),
                "fields_ok": ok,
                "fields_total": len(c["fields"]),
            }
        )
    mismatches = [
        {"case": c["name"], "doc_type": c["doc_type"], "field": f, "expected": v["expected"], "got": v["got"]}
        for c in (r.details or [])
        for f, v in c["fields"].items()
        if not v["ok"]
    ][:300]
    ref = reference_of(db, r)
    return {
        **run_out(r, users),
        "cases": cases,
        "fields_ok": ok_total,
        "fields_total": fields_total,
        "mismatches": mismatches,
        "reference": run_out(ref) if ref else None,
        "comparison": compare(ref, r) if ref else None,
    }


def reference_of(db: Session, r: ReferenceRun) -> ReferenceRun | None:
    """Évaluation de référence utilisée par le verdict de `r` (enregistrée dans son résumé)."""
    summary = r.summary or {}
    if summary.get("baseline_id"):
        try:
            uid = UUID(summary["baseline_id"])
        except ValueError:
            return None
        return db.query(ReferenceRun).filter(ReferenceRun.tenant_id == r.tenant_id, ReferenceRun.uuid == uid).first()
    if summary.get("previous_id"):
        ref = db.get(ReferenceRun, summary["previous_id"])
        return ref if ref and ref.tenant_id == r.tenant_id else None
    return None


# ------------------------------------------------------------------ comparaison


def _rate(ok: int, total: int) -> float | None:
    return round(100 * ok / total, 1) if total else None


def compare(base: ReferenceRun | None, cand: ReferenceRun | None) -> dict:
    """Comparaison champ par champ sur les cas et champs communs aux deux évaluations."""
    if not base or not cand or base.id == cand.id or not base.details or not cand.details:
        return {"status": "insuffisant", "common_fields": 0, "message": NO_PAIR}
    old = {(c["case_id"], f): v for c in base.details for f, v in c["fields"].items()}
    new = {(c["case_id"], f): v for c in cand.details for f, v in c["fields"].items()}
    common = old.keys() & new.keys()
    if not common:
        return {"status": "insuffisant", "common_fields": 0, "message": NO_COMMON}
    names = {c["case_id"]: (c["name"], c["doc_type"]) for c in cand.details}
    improved, regressed = [], []
    by_field: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])  # total, ok avant, ok après
    by_type: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for key in sorted(common):
        case_id, field = key
        name, doc_type = names.get(case_id, (str(case_id), "?"))
        a, b = old[key]["ok"], new[key]["ok"]
        for bucket in (by_field[field], by_type[doc_type]):
            bucket[0] += 1
            bucket[1] += a
            bucket[2] += b
        row = {
            "case": name,
            "doc_type": doc_type,
            "field": field,
            "expected": new[key]["expected"],
            "before": old[key]["got"],
            "after": new[key]["got"],
        }
        if a and not b:
            regressed.append(row)
        elif b and not a:
            improved.append(row)
    before = _rate(sum(old[k]["ok"] for k in common), len(common))
    after = _rate(sum(new[k]["ok"] for k in common), len(common))
    delta = round(after - before, 1)
    base_cls = {c["case_id"]: c.get("predicted_type") for c in base.details}
    cls_changes = [
        {
            "case": c["name"],
            "expected": c["doc_type"],
            "before": base_cls.get(c["case_id"]),
            "after": c.get("predicted_type"),
        }
        for c in cand.details
        if c["case_id"] in base_cls and base_cls[c["case_id"]] != c.get("predicted_type")
    ]
    failures = [
        {"case": c["name"], "doc_type": c["doc_type"], "error": c["error"]} for c in cand.details if c.get("error")
    ]
    if delta < -settings.REFERENCE_TOLERANCE or (regressed and delta < 0):
        status, message = (
            "regression",
            f"La candidate perd {abs(delta)} point(s) de précision ({len(regressed)} champ(s) régressé(s)).",
        )
    elif delta >= MIN_GAIN:
        status, message = (
            "amelioration",
            f"La configuration candidate gagne {delta} point(s) de précision par rapport à la configuration actuelle.",
        )
    else:
        status, message = (
            "stable",
            f"Écart de {delta:+} point(s) : aucune amélioration significative (seuil : {MIN_GAIN} point).",
        )
    return {
        "status": status,
        "message": message,
        "common_fields": len(common),
        "common_cases": len({k[0] for k in common}),
        "precision_before": before,
        "precision_after": after,
        "delta": delta,
        "classification_before": base.classification_accuracy,
        "classification_after": cand.classification_accuracy,
        "improved": improved[:200],
        "regressed": regressed[:200],
        "improved_count": len(improved),
        "regressed_count": len(regressed),
        "classification_changes": cls_changes,
        "failures": failures,
        "by_field": sorted(
            (
                {"field": f, "total": t, "before": _rate(a, t), "after": _rate(b, t)}
                for f, (t, a, b) in by_field.items()
            ),
            key=lambda x: (x["after"] or 0) - (x["before"] or 0),
        ),
        "by_type": [
            {"doc_type": d, "total": t, "before": _rate(a, t), "after": _rate(b, t)}
            for d, (t, a, b) in sorted(by_type.items())
        ],
        "recommendations": _recommend(status, regressed, failures, cls_changes, cand),
    }


def _recommend(status, regressed, failures, cls_changes, cand) -> list[str]:
    """Recommandations tirées des résultats (aucune formule générique sans lien avec les chiffres)."""
    out = []
    if status == "amelioration" and not regressed:
        out.append("Gain sans aucun champ régressé : la configuration candidate peut être adoptée.")
    if regressed:
        fields = sorted({r["field"] for r in regressed})
        out.append(f"Vérifier les champs régressés avant d'adopter : {', '.join(fields[:8])}.")
    if failures:
        out.append(
            f"{len(failures)} document(s) n'ont pas pu être traités : relancer l'évaluation ou vérifier le quota Groq."
        )
    if cls_changes:
        out.append(f"{len(cls_changes)} document(s) changent de type détecté : contrôler la classification.")
    if cand.mode == "heuristique":
        out.append(HEURISTIC_NOTE)
    if status == "stable" and not regressed:
        out.append("Pas de gain significatif : conserver la configuration actuelle évite un changement inutile.")
    return out


# ------------------------------------------------------------------ vue d'ensemble


def overview(db: Session, candidate: UUID | None) -> dict:
    tid = require_tenant()
    done = (
        db.query(ReferenceRun)
        .filter(ReferenceRun.tenant_id == tid, ReferenceRun.status == "done")
        .order_by(ReferenceRun.id.desc())
        .all()
    )
    cand = next((r for r in done if r.uuid == candidate), None) if candidate else None
    if cand is not None:
        prod = production_run(db, tid, exclude_id=cand.id)
    else:  # par défaut : la plus récente évaluation qui n'est pas celle de la production
        prod = production_run(db, tid)
        cand = next((r for r in done if not prod or r.id != prod.id), None)
    last = db.query(func.max(ReferenceRun.started_at)).filter(ReferenceRun.tenant_id == tid).scalar()
    latest = done[0] if done else None
    previous = next((r for r in done[1:] if latest and r.mode == latest.mode), None)

    def delta(attr):
        a = getattr(latest, attr) if latest else None
        b = getattr(previous, attr) if previous else None
        return round(a - b, 1) if a is not None and b is not None else None

    comparison = (
        compare(prod, cand)
        if prod and cand
        else {
            "status": "insuffisant",
            "common_fields": 0,
            "message": "Résultats insuffisants pour prendre une décision : "
            + (
                "aucune évaluation de la configuration en production "
                "(lancez une évaluation « complet » du modèle actuel)."
                if not prod
                else "aucune évaluation candidate terminée."
            ),
        }
    )
    running = db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.status == "running").first()
    return {
        "status": guard.effective_mode(),
        "last_evaluation": last.isoformat() if last else None,
        "stats": {
            "reference_documents": db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid).count(),
            "precision": latest.precision if latest else None,
            "precision_delta": delta("precision"),
            "classification": latest.classification_accuracy if latest else None,
            "classification_delta": delta("classification_accuracy"),
            "latest_mode": MODE_LABEL.get(latest.mode) if latest else None,
            "regressions": comparison.get("regressed_count") if comparison["status"] != "insuffisant" else None,
        },
        "production": production_view(db, tid),
        "candidate": candidate_view(cand) if cand else None,
        "candidates": [
            {
                "id": str(r.uuid),
                "label": f"{MODE_LABEL.get(r.mode)} · {r.model or 'sans IA'} · {r.started_at.astimezone():%d/%m %H:%M}",
                "precision": r.precision,
                "decision": r.decision,
            }
            for r in done
            if not prod or r.id != prod.id
        ][:50],
        "comparison": comparison,
        "can_adopt": _adoption_blocker(prod, cand, comparison, _active_run_id(db, tid)) is None,
        "adoption_blocker": _adoption_blocker(prod, cand, comparison, _active_run_id(db, tid)),
        "running": run_out(running) if running else None,
    }


# ------------------------------------------------------------------ décision


def _adoption_blocker(prod, cand, comparison, active_run_id: int | None = None) -> str | None:
    """Raison d'empêcher l'adoption, ou None. `active_run_id` : évaluation de la configuration active."""
    if cand is None:
        return "Aucune évaluation candidate terminée."
    if cand.status != "done" or cand.precision is None or not cand.total:
        return "L'évaluation candidate n'est pas terminée ou n'a pas de résultat exploitable."
    if cand.mode not in LLM_MODES or not cand.model:
        return "Une évaluation heuristique ne définit pas de configuration IA à adopter."
    if (cand.summary or {}).get("errors") and cand.summary["errors"] >= cand.total:
        return "Tous les documents de l'évaluation ont échoué."
    if (prod and cand.id == prod.id) or (active_run_id is not None and cand.id == active_run_id):
        return "Cette configuration est déjà en production."
    if prod and comparison.get("status") == "insuffisant":
        return comparison.get("message")
    return None


def adopt(db: Session, user: User, run_id: UUID, accept_regressions: bool, note: str | None) -> dict:
    tid = require_tenant()
    cand = db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.uuid == run_id).first()
    if cand is None:
        raise HTTPException(status_code=404, detail="Évaluation introuvable")
    prod = production_run(db, tid, exclude_id=cand.id)
    comparison = compare(prod, cand) if prod else {"status": "premiere"}
    if blocker := _adoption_blocker(prod, cand, comparison, _active_run_id(db, tid)):
        raise HTTPException(status_code=409, detail=blocker)
    if comparison.get("status") == "regression" and not accept_regressions:
        raise HTTPException(
            status_code=409,
            detail="Régression détectée : confirmez explicitement l'adoption malgré les champs régressés.",
        )
    previous = active_config(db, tid)
    previous_model = ai_config.active_model(tid)
    if previous:
        previous.active = False
    cfg = AIConfiguration(
        tenant_id=tid,
        model=cand.model,
        prompt_version=cand.prompt_version or ai_config.prompt_version(),
        previous_model=previous_model,
        run_id=cand.id,
        active=True,
        adopted_by=user.id,
        note=(note or "").strip()[:500] or None,
    )
    db.add(cfg)
    # L'évaluation adoptée devient la référence des prochains verdicts
    db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid).update({ReferenceRun.baseline: False})
    cand.baseline = True
    if cand.mode == "apprentissage" and cand.verdict not in PROMOTED:
        cand.verdict = "ok"  # exemples de cette évaluation mis en production (promoted_cutoff)
    cand.decision, cand.decided_by, cand.decided_at = "adoptee", user.id, utcnow()
    cand.decision_note = cfg.note
    db.flush()
    log_action(
        db,
        user.id,
        "quality.adopt",
        "reference_run",
        cand.id,
        {
            "modele": cand.model,
            "modele_precedent": previous_model,
            "mode": cand.mode,
            "precision": cand.precision,
            "ecart": comparison.get("delta"),
            "regressions_acceptees": comparison.get("status") == "regression",
        },
    )
    db.commit()
    ai_config.invalidate(tid)
    return {"model": cfg.model, "previous_model": previous_model}


def reject(db: Session, user: User, run_id: UUID, reason: str) -> None:
    tid = require_tenant()
    cand = db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.uuid == run_id).first()
    if cand is None:
        raise HTTPException(status_code=404, detail="Évaluation introuvable")
    if cand.status != "done":
        raise HTTPException(status_code=409, detail="Seule une évaluation terminée peut être refusée")
    prod = production_run(db, tid)
    if (prod and prod.id == cand.id) or _active_run_id(db, tid) == cand.id:
        raise HTTPException(status_code=409, detail="Cette configuration est en production : adoptez-en une autre")
    was_promoted = cand.mode == "apprentissage" and cand.verdict in PROMOTED and not cand.baseline
    if was_promoted:
        cand.verdict = "refusee"  # ses exemples ne servent plus en production : la version promue précédente reprend
    cand.decision, cand.decided_by, cand.decided_at = "refusee", user.id, utcnow()
    cand.decision_note = reason.strip()[:500]
    log_action(
        db,
        user.id,
        "quality.reject",
        "reference_run",
        cand.id,
        {"modele": cand.model, "mode": cand.mode, "exemples_retires": was_promoted},
    )
    db.commit()


# ------------------------------------------------------------------ historique


def history_query(db: Session, mode: str | None, days: int | None, search: str | None):
    tid = require_tenant()
    q = db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid)
    if mode:
        q = q.filter(ReferenceRun.mode == mode)
    if days:
        q = q.filter(ReferenceRun.started_at >= utcnow() - dt.timedelta(days=days))
    if search and search.strip():
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                ReferenceRun.model.ilike(like),
                ReferenceRun.mode.ilike(like),
                ReferenceRun.verdict.ilike(like),
                func.to_char(ReferenceRun.started_at, "DD/MM/YYYY HH24:MI").ilike(like),
                cast(ReferenceRun.precision, String).ilike(like),
            )
        )
    return q.order_by(ReferenceRun.id.desc())


def history(db: Session, mode, days, search, limit: int = 200) -> list[dict]:
    rows = history_query(db, mode, days, search).limit(limit).all()
    users = _users(db, [r.decided_by for r in rows])
    return [run_out(r, users) for r in rows]


def export_csv(db: Session, mode, days, search) -> tuple[str, int]:
    from app.features.integrations.export import spreadsheet_safe

    rows = history_query(db, mode, days, search).limit(5000).all()
    users = _users(db, [r.decided_by for r in rows])
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(
        [
            "Date",
            "Mode",
            "Modèle",
            "Version du prompt",
            "Documents traités",
            "Documents total",
            "Précision champs (%)",
            "Classification (%)",
            "Verdict",
            "Référence",
            "Décision",
            "Décidée par",
            "Motif",
            "Statut",
            "Erreur",
        ]
    )
    for r in rows:
        w.writerow(
            [
                spreadsheet_safe(v)
                for v in (
                    r.started_at.astimezone().strftime("%d/%m/%Y %H:%M"),
                    MODE_LABEL.get(r.mode, r.mode),
                    r.model or "",
                    r.prompt_version or "",
                    r.done,
                    r.total,
                    r.precision if r.precision is not None else "",
                    r.classification_accuracy if r.classification_accuracy is not None else "",
                    VERDICT_LABEL.get(r.verdict or "", r.verdict or ""),
                    "oui" if r.baseline else "",
                    {"adoptee": "Adoptée", "refusee": "Refusée"}.get(r.decision or "", ""),
                    users.get(r.decided_by, ""),
                    r.decision_note or "",
                    r.status,
                    r.error or "",
                )
            ]
        )
    return "﻿" + buf.getvalue(), len(rows)
