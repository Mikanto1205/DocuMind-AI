import datetime as dt
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.assistant import embeddings as embedding_service
from app.features.assistant.models import EmbeddingConfig, VectorSearchFeedback
from app.features.audit.service import log_action
from app.features.documents.models import Document
from app.features.integrations import templates as templates_service
from app.features.integrations.schemas import TemplateCreate, TemplateUpdate
from app.features.quality import decision as decision_service
from app.features.quality import finetune as finetune_service
from app.features.quality import harmonization, reference_set
from app.features.quality import service as reference_service
from app.features.quality.models import FinetuneExport, ReferenceCase, ReferenceRun
from app.features.users.models import User

router = APIRouter(prefix="/quality", tags=["quality"])
READ = ("admin", "superviseur", "auditeur")
MANAGE = ("admin", "superviseur")


class RefIn(BaseModel):
    document_id: UUID


class RefValuesIn(BaseModel):
    expected: dict[str, str] = Field(max_length=200)

    @field_validator("expected")
    @classmethod
    def _sizes(cls, v: dict[str, str]) -> dict[str, str]:
        if any(len(k) > 60 or len(x) > 2000 for k, x in v.items()):
            raise ValueError("Nom de champ (60) ou valeur (2000 caractères) trop long")
        return v


class RunIn(BaseModel):
    mode: Literal["heuristique", "complet", "apprentissage"] = "heuristique"
    model: str | None = Field(default=None, max_length=80, pattern=r"^[\w.:\-/]*$")


class AliasIn(BaseModel):
    alias: str = Field(min_length=2, max_length=80)
    canonical: str = Field(max_length=60)


class AliasRejectIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AliasUpdateIn(BaseModel):
    canonical: str | None = Field(default=None, max_length=60)
    active: bool | None = None
    note: str | None = Field(default=None, max_length=500)


class ApplyIn(BaseModel):
    integration_id: UUID
    template: str = Field(max_length=60)


# ───────── Jeu de référence ─────────
@router.get("/reference")
def reference(db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    return reference_set.overview(db)


@router.get("/reference/export")
def export_reference(
    search: str | None = Query(None, max_length=120),
    doc_type: str | None = Query(None, max_length=60),
    days: int | None = Query(None, ge=1, le=3650),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    body, n = reference_set.export_csv(db, search, doc_type, days)
    log_action(db, user.id, "quality.reference_export", "reference", None, {"cas": n, "format": "csv"})
    db.commit()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="jeu_reference.csv"', "Cache-Control": "no-store"},
    )


@router.get("/reference/candidates")
def candidates(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return reference_set.candidates(db)


@router.post("/reference", status_code=201)
def add_reference(body: RefIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    doc = get_owned(db, Document, body.document_id, "Document introuvable")
    try:
        case = reference_service.add_case(db, doc, user.id)
        log_action(db, user.id, "quality.reference_add", "document", doc.id, {})
        db.commit()
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(e)) from e
    except IntegrityError as e:  # ajout concurrent : l'index unique sur document_id tranche
        db.rollback()
        raise HTTPException(status_code=409, detail="Ce document est déjà dans le jeu de référence") from e
    return {"id": str(case.uuid)}


@router.delete("/reference/{case_id}", status_code=204)
def remove_reference(case_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    case = get_owned(db, ReferenceCase, case_id, "Cas introuvable")
    log_action(db, user.id, "quality.reference_remove", "document", case.document_id, {})
    db.delete(case)
    db.commit()


@router.put("/reference/{case_id}")
def update_reference(
    case_id: UUID, body: RefValuesIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))
):
    """Corrige la vérité terrain d'un cas (valeurs attendues), sans toucher au document source."""
    case = get_owned(db, ReferenceCase, case_id, "Cas introuvable")
    try:
        changed = reference_set.update_values(case, body.expected)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    if changed:
        # Noms des champs seulement : les valeurs restent hors du journal
        log_action(db, user.id, "quality.reference_update", "document", case.document_id, {"champs": changed})
    db.commit()
    db.refresh(case)
    return reference_set.case_out(case, reference_set.validations_of(db, case.tenant_id, [case.document_id]))


# ───────── Évaluations et validation avant adoption ─────────
class DecisionIn(BaseModel):
    accept_regressions: bool = False
    note: str | None = Field(default=None, max_length=500)


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


RunMode = Literal["heuristique", "complet", "apprentissage"]


@router.get("/evaluation")
def evaluation_overview(
    candidate: UUID | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))
):
    """En-tête, statistiques, configurations en production et candidate, comparaison et possibilité d'adopter."""
    return decision_service.overview(db, candidate)


@router.get("/runs")
def runs(
    mode: RunMode | None = None,
    days: int | None = Query(None, ge=1, le=3650),
    search: str | None = Query(None, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    return decision_service.history(db, mode, days, search)


@router.get("/runs/export")
def export_runs(
    mode: RunMode | None = None,
    days: int | None = Query(None, ge=1, le=3650),
    search: str | None = Query(None, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*READ)),
):
    """Historique des évaluations en CSV (séparateur « ; », UTF-8 avec BOM pour Excel), filtres appliqués."""
    body, n = decision_service.export_csv(db, mode, days, search)
    log_action(db, user.id, "quality.runs_export", "reference_run", None, {"lignes": n, "format": "csv"})
    db.commit()
    return Response(
        content=body.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="evaluations.csv"', "Cache-Control": "no-store"},
    )


@router.get("/runs/{run_id}")
def run_detail(run_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*READ))):
    r = get_owned(db, ReferenceRun, run_id, "Évaluation introuvable")
    return decision_service.run_detail(db, r)


@router.post("/runs", status_code=201)
def start_run(body: RunIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    """Lance une évaluation (test) : ne modifie jamais la configuration en production."""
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
    return decision_service.run_out(run)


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


@router.post("/runs/{run_id}/adopt")
def adopt_run(
    run_id: UUID, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    """Adopte la configuration évaluée : l'extraction utilise aussitôt son modèle (configuration active du tenant)."""
    return decision_service.adopt(db, user, run_id, body.accept_regressions, body.note)


@router.post("/runs/{run_id}/reject", status_code=204)
def reject_run(
    run_id: UUID, body: RejectIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    """Refuse la configuration : la production reste inchangée, les résultats et le motif sont conservés."""
    decision_service.reject(db, user, run_id, body.reason)


# ───────── Harmonisation des champs (correspondances nom variant → champ standard) ─────────
@router.get("/aliases")
def aliases(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return harmonization.overview(db)


@router.get("/aliases/{rule_id}")
def alias_detail(rule_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return harmonization.detail(db, rule_id)


@router.post("/aliases", status_code=201)
def add_alias(body: AliasIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return harmonization.create(db, user, body.alias, body.canonical)


@router.post("/aliases/{rule_id}/approve")
def approve_alias(rule_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return harmonization.approve(db, user, rule_id)


@router.post("/aliases/{rule_id}/reject")
def reject_alias(
    rule_id: UUID, body: AliasRejectIn | None = None, db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):  # fmt: skip
    return harmonization.reject(db, user, rule_id, body.reason if body else None)


@router.patch("/aliases/{rule_id}")
def update_alias(
    rule_id: UUID, body: AliasUpdateIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    return harmonization.update(db, user, rule_id, body.canonical, body.active, body.note)


@router.delete("/aliases/{rule_id}")
def delete_alias(rule_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Compatibilité : une règle n'est plus effacée (traçabilité) mais désactivée."""
    return harmonization.update(db, user, rule_id, None, False, None)


# ───────── Modèles ERP ─────────
@router.get("/erp-templates")
def erp_templates(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    """Modèles ERP (source unique), schémas des connecteurs, champs sources disponibles par type de document."""
    return templates_service.overview(db)


@router.get("/erp-templates/{template_id}")
def erp_template(template_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return templates_service.get(db, template_id)


@router.post("/erp-templates", status_code=201)
def create_erp_template(
    body: TemplateCreate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    return templates_service.create(db, user, body)


@router.put("/erp-templates/{template_id}")
def update_erp_template(
    template_id: UUID, body: TemplateUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    return templates_service.update(db, user, template_id, body)


@router.post("/erp-templates/{template_id}/reset")
def reset_erp_template(template_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return templates_service.reset(db, user, template_id)


@router.delete("/erp-templates/{template_id}", status_code=204)
def delete_erp_template(template_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    templates_service.delete(db, user, template_id)


@router.post("/erp-templates/apply")
def apply_template(body: ApplyIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Compatibilité : associe un modèle à une intégration (même action explicite que dans « Données &
    intégrations »). `template` : identifiant du modèle, ou clé d'un modèle fourni (« odoo_facture »…)."""
    from app.features.integrations.models import ErpTemplate
    from app.features.integrations.router import mapping_from_template
    from app.features.integrations.schemas import FromTemplateIn

    tid = require_tenant()
    templates_service.ensure_builtin(db, tid)
    q = db.query(ErpTemplate).filter(ErpTemplate.tenant_id == tid)
    legacy = {"odoo": "odoo_facture", "dolibarr": "dolibarr_facture"}.get(body.template, body.template)
    try:
        tpl = q.filter(ErpTemplate.uuid == UUID(body.template)).first()
    except ValueError:
        tpl = q.filter(ErpTemplate.builtin_key == legacy).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Modèle introuvable")
    return mapping_from_template(body.integration_id, FromTemplateIn(template_id=tpl.uuid), db, user)


# ───────── Export fine-tuning ─────────
class FinetuneCriteria(BaseModel):
    """Critères d'export : validés et appliqués par le serveur (les filtres de l'interface ne suffisent pas)."""

    date_from: dt.date | None = None
    date_to: dt.date | None = None
    doc_types: list[Annotated[str, Field(pattern=r"^[a-z0-9_]{1,60}$")]] = Field(default_factory=list, max_length=50)
    human_only: bool = True
    corrected_only: bool = True
    exclude_invalid: bool = True
    anonymize: bool = True
    exclude_bank: bool = True
    format: Literal["chat", "prompt_completion", "extraction"] = "chat"
    target: Literal["openai", "mistral", "together", "huggingface", "groq", "autre"] = "openai"

    @model_validator(mode="after")
    def _period(self):
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("La date de début doit précéder la date de fin.")
        return self


class FinetuneGenerateIn(FinetuneCriteria):
    confirm_nonconforming: bool = False


def _jsonl(content: bytes, filename: str) -> Response:
    headers = {"Content-Disposition": f"attachment; filename={filename}", "Cache-Control": "no-store"}
    return Response(content, media_type="application/x-ndjson", headers=headers)


@router.get("/finetune")
def finetune_overview(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """État, indicateurs (calculés en base), types de documents, formats et compatibilités."""
    return finetune_service.overview(db)


@router.post("/finetune/preview")
def finetune_preview(
    body: FinetuneCriteria,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=50),
    status: Literal["conforme", "non_conforme", "doublon"] | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    """Sélection et contrôle qualité, sans rien écrire : exemples, défauts, doublons, différences IA / humain."""
    return finetune_service.preview(db, body.model_dump(), page, size, status)


@router.post("/finetune/exports", status_code=201)
def finetune_generate(
    body: FinetuneGenerateIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    """Génère le JSONL (chiffré au repos) et l'enregistre dans l'historique, en succès comme en échec."""
    criteria = body.model_dump(exclude={"confirm_nonconforming"})
    row = finetune_service.generate(db, user, criteria, body.confirm_nonconforming)
    out = finetune_service.export_out(row, {user.id: user.full_name})
    if row.status != "termine":
        raise HTTPException(status_code=422, detail={"message": row.error, "export": out})
    return out


@router.get("/finetune/exports")
def finetune_history(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return finetune_service.history(db)


@router.get("/finetune/exports/{export_id}")
def finetune_export_detail(
    export_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))
):
    row = get_owned(db, FinetuneExport, export_id, "Export introuvable")
    author = db.get(User, row.created_by) if row.created_by else None
    return finetune_service.export_out(row, {author.id: author.full_name} if author else {}, detail=True)


@router.get("/finetune/exports/{export_id}/download")
def finetune_download(export_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    row = get_owned(db, FinetuneExport, export_id, "Export introuvable")
    content, filename = finetune_service.download(db, user, row)
    return _jsonl(content, filename)


@router.get("/finetune-export")
def finetune_export(
    corrected_only: bool = False,
    include_iban: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin")),
):
    """Compatibilité avec l'ancienne route : même génération (contrôlée, historisée), format chat, envoi direct.
    Comme avant, sans anonymisation (option de l'ancienne page) ; IBAN exclus sauf demande explicite."""
    criteria = {**finetune_service.default_criteria(), "corrected_only": corrected_only, "anonymize": False,
                "exclude_bank": not include_iban}  # fmt: skip
    row = finetune_service.generate(db, user, criteria, False)
    if row.status != "termine":
        raise HTTPException(status_code=422, detail=row.error)
    content, filename = finetune_service.download(db, user, row)
    return _jsonl(content, filename)


# ───────── Recherche vectorielle (embeddings) ─────────
class EmbedConfigIn(BaseModel):
    provider: Literal["openai", "mistral", "ollama", "compatible"]
    base_url: str = Field(min_length=8, max_length=255)
    model: str = Field(min_length=1, max_length=80, pattern=r"^[\w.:\-/]+$")
    # Vide : conserver la clé déjà enregistrée ; jamais renvoyée par l'API
    api_key: str | None = Field(default=None, max_length=300)


class ReindexIn(BaseModel):
    scope: Literal["a_faire", "tout", "selection"] = "a_faire"
    document_ids: list[UUID] = Field(default_factory=list, max_length=500)


class VectorSearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    k: int = Field(default=8, ge=1, le=20)


class FeedbackIn(BaseModel):
    query: str = Field(min_length=3, max_length=300)
    document_id: UUID
    chunk_index: int | None = Field(default=None, ge=0)
    rating: Literal["pertinent", "partiel", "non"]


class CleanIn(BaseModel):
    orphans: bool = True
    other_models: bool = False
    legacy: bool = False


PROVIDERS_NEED_KEY = {k: v["needs_key"] for k, v in embedding_service.PROVIDERS.items()}


def _cfg_from(body: EmbedConfigIn, db: Session) -> embedding_service.Cfg:
    row = embedding_service.config_row(db, require_tenant())
    key = (body.api_key or "").strip() or (embedding_service._decrypt(row.api_key_enc) if row else "")
    return embedding_service.Cfg(
        body.provider, body.base_url.strip().rstrip("/"), body.model.strip(), key, "organisation"
    )


@router.get("/vector")
def vector_status(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    return embedding_service.status(db)


@router.get("/vector/providers")
def vector_providers(user: User = Depends(require_roles(*MANAGE))):
    """Fournisseurs compatibles OpenAI réellement pris en charge, et modèles connus (dimension indicative)."""
    return [{"id": k, **v} for k, v in embedding_service.PROVIDERS.items()]


@router.post("/vector/test")
def vector_test(body: EmbedConfigIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Vrai appel au fournisseur (sans rien enregistrer) : dimension réelle des vecteurs, ou l'erreur."""
    return embedding_service.test_connection(_cfg_from(body, db))


@router.put("/vector/config")
def vector_config(body: EmbedConfigIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Enregistre la configuration seulement si la connexion réussit (sinon la configuration en place reste)."""
    tid = require_tenant()
    cfg = _cfg_from(body, db)
    if PROVIDERS_NEED_KEY.get(cfg.provider) and not cfg.api_key:
        raise HTTPException(status_code=422, detail="Clé API requise pour ce fournisseur")
    result = embedding_service.test_connection(cfg)
    if not result["ok"]:
        raise HTTPException(status_code=409, detail=f"Configuration non enregistrée : {result['error']}")
    row = embedding_service.config_row(db, tid)
    previous = (row.model, row.dimension) if row else None
    if row is None:
        row = EmbeddingConfig(tenant_id=tid)
        db.add(row)
    row.provider, row.base_url, row.model, row.enabled = cfg.provider, cfg.base_url, cfg.model, True
    if (body.api_key or "").strip():
        row.api_key_enc = embedding_service.encrypt_key(body.api_key.strip())
    row.dimension, row.last_test_at, row.last_test_ok, row.last_test_error = result["dimension"], utcnow(), True, None
    row.updated_by, row.updated_at = user.id, utcnow()
    # Noms seulement : jamais la clé ni l'adresse complète dans le journal
    log_action(
        db,
        user.id,
        "vector.config",
        "embedding",
        None,
        {"fournisseur": cfg.provider, "modele": cfg.model, "dimension": result["dimension"]},
    )
    db.commit()
    changed = previous is not None and previous != (cfg.model, result["dimension"])
    return {**result, "reindex_required": changed or previous is None}


@router.delete("/vector/config", status_code=204)
def vector_disable(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Désactive la configuration de l'organisation (l'index est conservé ; le serveur reprend son éventuelle
    configuration .env)."""
    row = embedding_service.config_row(db, require_tenant())
    if row:
        row.enabled = False
        log_action(db, user.id, "vector.disable", "embedding", None, {})
        db.commit()


@router.post("/vector/reindex")
def vector_reindex(
    body: ReindexIn | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))
):
    body = body or ReindexIn()
    try:
        run = embedding_service.start_index(db, user.id, body.scope, body.document_ids)
    except embedding_service.EmbedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    log_action(db, user.id, "vector.reindex", "embedding", None, {"portee": body.scope, "documents": run.total})
    db.commit()
    return {"ok": True, "run_id": run.id, "total": run.total}


@router.post("/vector/retry")
def vector_retry(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    """Relance l'indexation des documents en échec (tentatives remises à zéro)."""
    try:
        run = embedding_service.retry_failed(db, user.id)
    except embedding_service.EmbedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    log_action(db, user.id, "vector.retry", "embedding", None, {"documents": run.total})
    db.commit()
    return {"ok": True, "run_id": run.id, "total": run.total}


@router.post("/vector/sync")
def vector_sync(db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    """Compare documents et index, enregistre la date de synchronisation. N'indexe ni ne supprime rien."""
    report = embedding_service.sync_report(db)
    embedding_service.record_sync(db, user.id, report)
    return report


@router.get("/vector/clean")
def vector_clean_preview(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    return embedding_service.clean_preview(db)


@router.post("/vector/clean")
def vector_clean(body: CleanIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Supprime uniquement les entrées vectorielles ciblées ; jamais les documents ni les données métier."""
    deleted = embedding_service.clean(db, user.id, body.orphans, body.other_models, body.legacy)
    log_action(db, user.id, "vector.clean", "embedding", None, deleted)
    db.commit()
    return deleted


@router.post("/vector/search")
def vector_search(body: VectorSearchIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    try:
        return embedding_service.search_passages(db, body.query.strip(), body.k)
    except embedding_service.EmbedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/vector/feedback", status_code=201)
def vector_feedback(body: FeedbackIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*MANAGE))):
    tid = require_tenant()
    doc = get_owned(db, Document, body.document_id, "Document introuvable")
    cfg = embedding_service.get_config(db, tid)
    db.add(
        VectorSearchFeedback(
            tenant_id=tid,
            user_id=user.id,
            query=body.query.strip(),
            document_id=doc.id,
            chunk_index=body.chunk_index,
            model=cfg.model if cfg else "",
            rating=body.rating,
        )
    )
    db.commit()
    return {"ok": True}
