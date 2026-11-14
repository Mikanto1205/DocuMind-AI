import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.tenant_context import require_tenant
from app.features.assistant import embeddings as embedding_service
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.extraction import aliases as alias_service
from app.features.extraction.llm import SYSTEM_PROMPT, USER_PROMPT
from app.features.extraction.models import FieldAlias
from app.features.integrations import mapping as mapping_service
from app.features.integrations.models import Integration
from app.features.quality import service as reference_service
from app.features.quality.models import ReferenceCase, ReferenceRun
from app.features.users.models import User

router = APIRouter(prefix="/quality", tags=["quality"])
READ = ("admin", "superviseur", "auditeur")
MANAGE = ("admin", "superviseur")


class RefIn(BaseModel):
    document_id: UUID


class RunIn(BaseModel):
    mode: Literal["heuristique", "complet", "apprentissage"] = "heuristique"
    model: str | None = Field(default=None, max_length=80, pattern=r"^[\w.:\-/]*$")


class AliasIn(BaseModel):
    alias: str = Field(min_length=2, max_length=80)
    canonical: str = Field(max_length=60)


class ApplyIn(BaseModel):
    integration_id: UUID
    template: str = Field(max_length=60)


# ───────── Jeu de référence ─────────
@router.get("/reference")
def reference(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    tid = require_tenant()
    cases = db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid).order_by(ReferenceCase.id).all()
    return {
        "cases": [
            {
                "id": str(c.uuid),
                "name": c.name,
                "doc_type": c.doc_type,
                "document_id": str(c.document_uuid),
                "fields": len(c.expected),
                "created_at": c.created_at.isoformat(),
            }
            for c in cases
        ]
    }


@router.get("/reference/candidates")
def candidates(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    used = db.query(ReferenceCase.document_id).filter(ReferenceCase.tenant_id == tid)
    docs = (
        db.query(Document)
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(["valide", "integre"]),
            Document.ocr_text.isnot(None),
            Document.doc_type.notin_(["autre", "inconnu"]),
            Document.id.notin_(used),
        )
        .order_by(Document.validated_at.desc())
        .limit(100)
        .all()
    )
    return [{"id": str(d.uuid), "filename": d.filename, "doc_type": d.doc_type} for d in docs]


@router.post("/reference", status_code=201)
def add_reference(body: RefIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    doc = get_owned(db, Document, body.document_id, "Document introuvable")
    try:
        case = reference_service.add_case(db, doc, user.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    log_action(db, user.id, "quality.reference_add", "document", doc.id, {})
    db.commit()
    return {"id": str(case.uuid)}


@router.delete("/reference/{case_id}", status_code=204)
def remove_reference(case_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    case = get_owned(db, ReferenceCase, case_id, "Cas introuvable")
    log_action(db, user.id, "quality.reference_remove", "document", case.document_id, {})
    db.delete(case)
    db.commit()


# ───────── Évaluations ─────────
def _run_out(r: ReferenceRun, detail: bool = False) -> dict:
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
        )
    }
    out["id"] = str(r.uuid)
    out["started_at"] = r.started_at.isoformat()
    out["finished_at"] = r.finished_at.isoformat() if r.finished_at else None
    if detail:
        out["mismatches"] = [
            {"case": c["name"], "doc_type": c["doc_type"], "field": f, "expected": v["expected"], "got": v["got"]}
            for c in (r.details or [])
            for f, v in c["fields"].items()
            if not v["ok"]
        ][:200]
    return out


@router.get("/runs")
def runs(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    tid = require_tenant()
    return [
        _run_out(r)
        for r in db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid).order_by(ReferenceRun.id.desc()).limit(20)
    ]


@router.get("/runs/{run_id}")
def run_detail(run_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    r = get_owned(db, ReferenceRun, run_id, "Évaluation introuvable")
    return _run_out(r, detail=True)


@router.post("/runs", status_code=201)
def start_run(body: RunIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    if db.query(ReferenceCase).filter(ReferenceCase.tenant_id == tid).count() == 0:
        raise HTTPException(
            status_code=409, detail="Le jeu de référence est vide : ajoutez d'abord des documents validés."
        )
    try:
        run = reference_service.start_run(db, body.mode, (body.model or "").strip() or None, user.id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    log_action(db, user.id, "quality.run", "reference_run", run.id, {"mode": run.mode, "model": run.model})
    db.commit()
    return _run_out(run)


@router.post("/runs/{run_id}/baseline")
def set_baseline(run_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    r = db.query(ReferenceRun).filter(ReferenceRun.uuid == run_id, ReferenceRun.tenant_id == tid).first()
    if not r or r.status != "done":
        raise HTTPException(status_code=409, detail="Seule une évaluation terminée peut servir de référence")
    db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid).update({ReferenceRun.baseline: False})
    r.baseline, r.verdict = True, "reference"
    log_action(db, user.id, "quality.baseline", "reference_run", r.id, {})
    db.commit()
    return {"ok": True}


# ───────── Alias de champs (règles de mapping) ─────────
@router.get("/aliases")
def aliases(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    learned = db.query(FieldAlias).filter(FieldAlias.tenant_id == tid).order_by(FieldAlias.id).all()
    return {
        "suggestions": alias_service.suggest(db),
        "builtin": len(alias_service.BUILTIN),
        "canonical": sorted(alias_service.ALL),
        "learned": [{"id": str(a.uuid), "alias": a.alias, "canonical": a.canonical} for a in learned],
    }


@router.post("/aliases", status_code=201)
def add_alias(body: AliasIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    tid = require_tenant()
    alias = alias_service.key(body.alias)
    if body.canonical not in alias_service.ALL or alias == body.canonical or not alias:
        raise HTTPException(status_code=400, detail="Alias ou champ standard invalide")
    row = db.query(FieldAlias).filter(FieldAlias.tenant_id == tid, FieldAlias.alias == alias).first()
    if row:
        row.canonical = body.canonical
    else:
        db.add(FieldAlias(tenant_id=tid, alias=alias, canonical=body.canonical))
    log_action(db, user.id, "quality.alias", "field_alias", None, {"alias": alias, "canonical": body.canonical})
    db.commit()
    alias_service.invalidate()
    return {"ok": True}


@router.delete("/aliases/{alias_id}", status_code=204)
def delete_alias(alias_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    row = get_owned(db, FieldAlias, alias_id, "Alias introuvable")
    db.delete(row)
    log_action(db, user.id, "quality.alias_delete", "field_alias", row.id, {})
    db.commit()
    alias_service.invalidate()


# ───────── Modèles ERP ─────────
@router.get("/erp-templates")
def erp_templates(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    return {
        "templates": [{"id": k, **v} for k, v in mapping_service.TEMPLATES.items()],
        "integrations": [
            {"id": str(i.uuid), "name": i.name, "kind": i.kind}
            for i in db.query(Integration).filter(Integration.tenant_id == tid).order_by(Integration.id)
        ],
    }


@router.post("/erp-templates/apply")
def apply_template(body: ApplyIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    tid = require_tenant()
    tpl = mapping_service.TEMPLATES.get(body.template)
    integ = db.query(Integration).filter(Integration.uuid == body.integration_id, Integration.tenant_id == tid).first()
    if not tpl or not integ:
        raise HTTPException(status_code=404, detail="Modèle ou intégration introuvable")
    integ.mapping = dict(tpl["mapping"])
    log_action(db, user.id, "integration.template", "integration", integ.id, {"modele": body.template})
    db.commit()
    return {"ok": True, "integration": integ.name}


# ───────── Export fine-tuning ─────────
@router.get("/finetune-export")
def finetune_export(
    corrected_only: bool = False,
    include_iban: bool = False,
    limit: int = Query(5000, ge=1, le=20000),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    tid = require_tenant()
    q = (
        db.query(Document)
        .options(selectinload(Document.fields))
        .filter(
            Document.tenant_id == tid,
            Document.status.in_(["valide", "integre"]),
            Document.ocr_text.isnot(None),
            Document.doc_type.notin_(["autre", "inconnu"]),
        )
    )
    if corrected_only:
        q = q.filter(Document.had_corrections.is_(True))
    lines = []
    for d in q.order_by(Document.id).limit(limit):
        fields = {
            f.name: {"value": f.value.strip(), "confidence": 1.0}
            for f in d.fields
            if f.value and f.value.strip() and f.status in ("ok", "corrige") and (include_iban or f.name != "iban")
        }
        if not fields:
            continue
        answer = json.dumps(
            {"doc_type": d.doc_type, "language": d.language or "fr", "fields": fields}, ensure_ascii=False
        )
        prompt = USER_PROMPT.replace("{{EXAMPLES}}", "").replace("{{TEXT}}", d.ocr_text[:8000])
        lines.append(
            json.dumps(
                {
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": answer},
                    ]
                },
                ensure_ascii=False,
            )
        )
    # Export de données d'entraînement : contient des données personnelles, tracé dans l'audit (RGPD)
    log_action(
        db,
        user.id,
        "quality.finetune_export",
        "document",
        None,
        {"lignes": len(lines), "corriges_seulement": corrected_only, "iban": include_iban},
    )
    db.commit()
    return Response(
        "\n".join(lines) + ("\n" if lines else ""),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": "attachment; filename=documind_finetune.jsonl"},
    )


# ───────── Recherche vectorielle ─────────
@router.get("/vector")
def vector_status(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return embedding_service.status(db)


@router.post("/vector/reindex")
def vector_reindex(user: User = Depends(require_roles(*MANAGE))):
    if not embedding_service.enabled():
        raise HTTPException(status_code=409, detail="Recherche vectorielle désactivée")
    if not embedding_service.reindex_async():
        raise HTTPException(status_code=409, detail="Une indexation est déjà en cours")
    return {"ok": True}
