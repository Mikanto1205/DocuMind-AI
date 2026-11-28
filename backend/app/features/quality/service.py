"""Jeu de référence et évaluation : la vérité terrain = valeurs validées par un humain.
Sert aussi de garde-fou à la boucle d'apprentissage (mode « apprentissage »)."""

import datetime as dt
import logging
import re
import threading

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant, tenant_scope
from app.features.documents.models import Document
from app.features.extraction import ai_config
from app.features.extraction.doctypes import EXTRA_TYPES
from app.features.extraction.heuristics import heuristic_extract
from app.features.extraction.llm import extract_with_llm
from app.features.extraction.llm_guard import LLMBlocked
from app.features.quality.models import ReferenceCase, ReferenceRun
from app.features.rules.service import parse_date, to_number

log = logging.getLogger("documind.reference")
VALID_TYPES = {"facture", "contrat", "cv", "bon_commande", "bon_livraison", "recu"} | set(EXTRA_TYPES)
NUMERIC = {
    "montant_ht",
    "tva",
    "montant_ttc",
    "montant",
    "quantite",
    "prix_unitaire",
    "solde_initial",
    "solde_final",
    "total_debits",
    "total_credits",
}
LLM_MODES = ("complet", "apprentissage")


def _norm(s) -> str:
    return re.sub(r"[\W_]+", "", str(s).lower())


def same(name: str, expected, got) -> bool:
    if got is None or str(got).strip() == "":
        return False
    if "date" in name or name == "echeance":
        a, b = parse_date(expected), parse_date(got)
        if a and b:
            return a == b
    if name in NUMERIC:
        a, b = to_number(expected), to_number(got)
        if a is not None and b is not None:
            return abs(a - b) < 0.01
    return _norm(expected) == _norm(got)


def predict(
    text: str, mode: str, model: str | None, cutoff: dt.datetime | None = None, exclude_id: int | None = None
) -> tuple[str, dict[str, str]]:
    """heuristique : regex seules ; complet : LLM sans exemples (compare des modèles) ;
    apprentissage : LLM avec les exemples validés jusqu'à `cutoff` (évalue une nouvelle série d'exemples)."""
    from app.features.extraction.pipeline import normalize_type

    heur = heuristic_extract(text)
    fields = {k: str(v["value"]) for k, v in heur["fields"].items() if v.get("value")}
    doc_type = heur["doc_type"]
    if mode in LLM_MODES:
        try:
            res = extract_with_llm(
                text, use_examples=mode == "apprentissage", model=model, cutoff=cutoff, exclude_id=exclude_id
            )
        except LLMBlocked:  # document gardé en local : évalué comme il sera réellement traité
            return doc_type, fields
        for k, item in (res.get("fields") or {}).items():
            v = item.get("value") if isinstance(item, dict) else item
            if v not in (None, ""):
                fields[str(k).strip().lower().replace(" ", "_")] = str(v).strip()
        t = normalize_type(res.get("doc_type"))
        if t in VALID_TYPES:
            doc_type = t
        if heur["doc_type"] == "releve_bancaire":
            doc_type = "releve_bancaire"
    return doc_type, fields


def add_case(db: Session, doc: Document, user_id: int | None) -> ReferenceCase:
    tid = require_tenant()
    if doc.status not in ("valide", "integre") or not (doc.ocr_text or "").strip():
        raise ValueError("Seuls les documents validés avec un texte OCR peuvent entrer dans le jeu")
    if doc.tenant_id != tid:
        raise ValueError("Document d'un autre tenant")
    if db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid, ReferenceCase.document_id == doc.id).first():
        raise ValueError("Ce document est déjà dans le jeu de référence")
    twin = (
        db.query(ReferenceCase.name)
        .join(Document, Document.id == ReferenceCase.document_id)
        .filter(ReferenceCase.tenant_id == tid, Document.sha256 == doc.sha256)
        .first()
    )
    if twin:
        raise ValueError(f"Un document identique (même fichier) est déjà dans le jeu de référence : « {twin[0]} »")
    expected = {
        f.name: f.value.strip() for f in doc.fields if f.value and f.value.strip() and f.status in ("ok", "corrige")
    }
    if not expected:
        raise ValueError("Aucun champ validé à utiliser comme vérité terrain")
    case = ReferenceCase(
        tenant_id=tid,
        document_id=doc.id,
        name=doc.filename,
        doc_type=doc.doc_type,
        ocr_text=doc.ocr_text,
        expected=expected,
        created_by=user_id,
    )
    db.add(case)
    db.flush()
    return case


def start_run(db: Session, mode: str, model: str | None, user_id: int | None) -> ReferenceRun:
    tid = require_tenant()
    if db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.status == "running").first():
        raise ValueError("Une évaluation est déjà en cours")
    run = ReferenceRun(
        tenant_id=tid,
        mode=mode,
        model=(model or ai_config.active_model(tid)) if mode in LLM_MODES else None,
        prompt_version=ai_config.prompt_version() if mode in LLM_MODES else None,
        created_by=user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    threading.Thread(target=_execute, args=(run.id, tid), daemon=True, name="reference-run").start()
    return run


def _execute(run_id: int, tid: int) -> None:
    with tenant_scope(tid):
        _evaluate(run_id, tid)


def _evaluate(run_id: int, tid: int) -> None:
    db = SessionLocal()
    try:
        run = db.get(ReferenceRun, run_id)
        if not run or run.tenant_id != tid:
            return
        cases = db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid).order_by(ReferenceCase.id).all()
        run.total = len(cases)
        db.commit()
        details, ok, tot, cls_ok, errors = [], 0, 0, 0, 0
        for i, c in enumerate(cases):
            err, predicted, got = None, None, {}
            try:
                predicted, got = predict(c.ocr_text, run.mode, run.model, run.started_at, c.document_id)
            except Exception as exc:
                err, errors = str(exc)[:200], errors + 1
            fields = {}
            for name, exp in c.expected.items():
                good = same(name, exp, got.get(name))
                fields[name] = {"expected": exp, "got": got.get(name), "ok": good}
                tot += 1
                ok += good
            cls_ok += predicted == c.doc_type
            details.append(
                {
                    "case_id": c.id,
                    "name": c.name,
                    "doc_type": c.doc_type,
                    "predicted_type": predicted,
                    "error": err,
                    "fields": fields,
                }
            )
            run.done = i + 1
            db.commit()
        if cases and errors == len(cases):
            raise RuntimeError("Toutes les extractions ont échoué.")
        run.precision = round(100 * ok / tot, 1) if tot else None
        run.classification_accuracy = round(100 * cls_ok / len(cases), 1) if cases else None
        run.details = details
        summary: dict = {"errors": errors}
        base = (
            db.query(ReferenceRun)
            .filter(
                ReferenceRun.tenant_id == tid,
                ReferenceRun.baseline.is_(True),
                ReferenceRun.status == "done",
                ReferenceRun.id != run.id,
            )
            .first()
        )
        if run.mode == "apprentissage":
            summary.update(_learning_verdict(db, run, details, tid))
        elif base is None:
            run.baseline, run.verdict = True, "reference"
        elif base.precision is not None and run.precision is not None:
            old = {(c["case_id"], f): v["ok"] for c in (base.details or []) for f, v in c["fields"].items()}
            new = {(c["case_id"], f): v["ok"] for c in details for f, v in c["fields"].items()}
            common = old.keys() & new.keys()
            delta = round(run.precision - base.precision, 1)
            summary.update(
                baseline_id=str(base.uuid),
                delta=delta,
                regressions=sum(1 for k in common if old[k] and not new[k]),
                improvements=sum(1 for k in common if not old[k] and new[k]),
            )
            run.verdict = "ok" if delta >= -settings.REFERENCE_TOLERANCE else "regression"
        run.summary, run.status, run.finished_at = summary, "done", utcnow()
        db.commit()
    except Exception as exc:
        log.exception("Échec de l'évaluation %s", run_id)
        db.rollback()
        db.execute(
            update(ReferenceRun)
            .where(ReferenceRun.id == run_id)
            .values(status="error", error=str(exc)[:300], finished_at=utcnow())
        )
        db.commit()
    finally:
        db.close()


def _field_results(details: list) -> dict:
    return {(c["case_id"], f): v["ok"] for c in details for f, v in c["fields"].items()}


def _learning_verdict(db: Session, run: ReferenceRun, details: list, tid: int) -> dict:
    """Promotion de la nouvelle série d'exemples seulement si elle ne fait pas régresser la précision
    sur les champs communs avec la version promue précédente. Audit + notification dans tous les cas."""
    from app.features.audit.service import log_action
    from app.features.extraction.fewshot import PROMOTED

    prev = (
        db.query(ReferenceRun)
        .filter(
            ReferenceRun.tenant_id == tid,
            ReferenceRun.mode == "apprentissage",
            ReferenceRun.status == "done",
            ReferenceRun.verdict.in_(PROMOTED),
            ReferenceRun.id != run.id,
        )
        .order_by(ReferenceRun.id.desc())
        .first()
    )
    out: dict = {}
    if prev is None:
        run.verdict = "reference"  # première version : rien à comparer, elle devient la référence
    else:
        old, new = _field_results(prev.details or []), _field_results(details)
        common = old.keys() & new.keys()
        delta = (
            round(100 * (sum(new[k] for k in common) - sum(old[k] for k in common)) / len(common), 1) if common else 0.0
        )
        out = {
            "previous_id": prev.id,
            "delta": delta,
            "compared_fields": len(common),
            "regressions": sum(1 for k in common if old[k] and not new[k]),
            "improvements": sum(1 for k in common if not old[k] and new[k]),
        }
        run.verdict = "ok" if delta >= -settings.REFERENCE_TOLERANCE else "regression"
    promoted = run.verdict in PROMOTED
    log_action(
        db,
        None,
        "learning.promoted" if promoted else "learning.rejected",
        "reference_run",
        run.id,
        {"precision": run.precision, **out},
        tenant_id=tid,
    )
    delta_txt = f" (écart {out['delta']:+.1f} pts)" if out else ""
    from app.features.notifications.service import publish

    publish(
        db,
        tid,
        category="qualite",
        type="evenement",
        priority="info" if promoted else "elevee",
        title="Nouveaux exemples d'apprentissage en production" if promoted else "Apprentissage refusé : régression",
        message=(
            f"Évaluation {str(run.uuid)[:8]} : précision {run.precision} %{delta_txt}. "
            + (
                "Les documents validés récemment servent désormais d'exemples à l'IA."
                if promoted
                else "La version précédente des exemples reste en production ; vérifiez les dernières corrections."
            )
        ),
        link="/quality",
        dedup_key=f"qualite:apprentissage:{run.uuid}",
        payload={"run_id": str(run.uuid), **out},
    )
    return out


def corrections_since_last_learning(db: Session, tid: int) -> int:
    last = (
        db.query(ReferenceRun.started_at)
        .filter(ReferenceRun.tenant_id == tid, ReferenceRun.mode == "apprentissage")
        .order_by(ReferenceRun.id.desc())
        .limit(1)
        .scalar()
    )
    q = db.query(Document).filter(
        Document.tenant_id == tid, Document.status.in_(("valide", "integre")), Document.had_corrections.is_(True)
    )
    if last is not None:
        q = q.filter(Document.validated_at > last)
    return q.count()


def maybe_start_learning(tid: int) -> ReferenceRun | None:
    """Après une validation : lance la boucle d'apprentissage si LEARNING_TRIGGER documents corrigés
    ont été validés depuis la dernière. Jamais bloquant pour la validation."""
    if settings.LEARNING_TRIGGER <= 0:
        return None
    from app.features.audit.service import log_action

    try:
        with tenant_scope(tid), SessionLocal() as db:
            n = corrections_since_last_learning(db, tid)
            if n < settings.LEARNING_TRIGGER:
                return None
            if not db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid).first():
                return None  # pas de jeu de référence : impossible de valider avant mise en production
            try:
                run = start_run(db, "apprentissage", None, None)
            except ValueError:
                return None  # une évaluation tourne déjà
            log_action(db, None, "learning.start", "reference_run", run.id, {"corrections": n}, tenant_id=tid)
            db.commit()
            return run
    except Exception:
        log.exception("Déclenchement de la boucle d'apprentissage impossible")
        return None


def recover() -> None:
    """Au démarrage : les évaluations restées « en cours » ont été interrompues."""
    try:
        with SessionLocal() as db:
            db.execute(
                update(ReferenceRun)
                .where(ReferenceRun.status == "running")
                .values(status="error", error="Interrompue par un redémarrage", finished_at=utcnow())
            )
            db.commit()
    except Exception:
        log.exception("recover() a échoué")
