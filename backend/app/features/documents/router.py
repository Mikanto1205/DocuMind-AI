import datetime as dt
import logging
import re
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import func, literal_column, or_
from sqlalchemy.orm import Session, defer, selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_owned, require_roles
from app.core.migrate import SEARCH_CONFIG
from app.core.orm import utcnow
from app.core.storage import delete_file, read_file
from app.core.tenant_context import require_tenant
from app.features.anomalies.models import Anomaly
from app.features.anomalies.service import refresh_anomalies
from app.features.audit.service import log_action
from app.features.documents import access as doc_access
from app.features.documents.models import Document, ExtractionField, ValidationEvent
from app.features.documents.schemas import DocumentDetail, DocumentOut, FieldsUpdate, RejectIn
from app.features.extraction import jobs
from app.features.ingestion.service import IngestError, ingest_bytes, validate
from app.features.integrations.export import build_payload, push_to_integrations
from app.features.quality import service as reference_service
from app.features.rules.service import to_number
from app.features.users.models import User

router = APIRouter(prefix="/documents", tags=["documents"])
WRITE = ("operateur", "superviseur", "admin")
ACCOUNTING = {"facture", "bon_commande", "bon_livraison", "recu", "releve_bancaire"}
BUSY = ("uploaded", "processing")
MAX_FILES = 20


def _get(db: Session, doc_id: UUID, user: User) -> Document:
    """Document de l'espace courant, et accessible au rôle (un document sensible reste invisible : 404)."""
    return doc_access.ensure_access(user, get_owned(db, Document, doc_id, "Document introuvable"))


def _reindex(tid: int, doc_id: int) -> None:
    """Index vectoriel du document mis à jour en arrière-plan, si un fournisseur d'embeddings est configuré."""
    from app.features.assistant import embeddings as embedding_service

    if embedding_service.enabled(tid):
        embedding_service.index_soon(tid, [doc_id])


def _not_busy(doc: Document) -> None:
    if doc.status in BUSY:
        raise HTTPException(status_code=409, detail="Document en cours de traitement : réessayez dans un instant")


def _like(value: str) -> str:
    return "%" + value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _tsquery(value: str) -> str | None:
    """Requête plein texte « mot1:* & mot2:* » (préfixes) ; seuls les caractères de mots sont gardés,
    la saisie ne peut donc pas injecter d'opérateur tsquery."""
    words = re.findall(r"\w+", value.lower())[:10]
    return " & ".join(f"{w}:*" for w in words) or None


@router.post("/upload", response_model=list[DocumentOut], status_code=201)
async def upload(
    files: list[UploadFile] = File(...), db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))
):
    tid = require_tenant()
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail=f"{MAX_FILES} fichiers maximum par envoi")
    items = []
    for f in files:
        if f.size is not None and f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"{f.filename} dépasse {settings.MAX_UPLOAD_MB} Mo")
        content = await f.read()
        try:
            validate(f.filename, content)
        except IngestError as e:
            raise HTTPException(status_code=e.status, detail=e.detail) from e
        items.append((f.filename, content))
    created = [ingest_bytes(db, name, content, "upload", user.id, tid) for name, content in items]
    db.commit()
    for d in created:
        db.refresh(d)
        jobs.enqueue(d.id)
    return created


@router.get("", response_model=list[DocumentOut])
def list_documents(
    search: str | None = None,
    status: str | None = None,
    doc_type: str | None = None,
    supplier: str | None = None,
    min_amount: float | None = Query(None, ge=0),
    max_amount: float | None = Query(None, ge=0),
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    has_anomalies: bool | None = None,
    escalated: bool | None = None,
    min_fraud_score: int | None = Query(None, ge=0, le=100),
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    tid = require_tenant()
    q = (
        db.query(Document)
        .filter(Document.tenant_id == tid)
        .options(
            defer(Document.ocr_text),
            selectinload(Document.anomalies),
            selectinload(Document.uploader),
            selectinload(Document.assignee),
        )
    )
    if status:
        q = q.filter(Document.status == status)
    if doc_type:
        q = q.filter(Document.doc_type == doc_type)
    if escalated is not None:
        q = q.filter(Document.escalated == escalated)
    if min_fraud_score is not None:
        q = q.filter(Document.fraud_score >= min_fraud_score)
    if date_from:
        q = q.filter(Document.created_at >= dt.datetime.combine(date_from, dt.time.min, dt.UTC))
    if date_to:
        q = q.filter(Document.created_at <= dt.datetime.combine(date_to, dt.time.max, dt.UTC))
    if supplier and supplier.strip():
        like = _like(supplier)
        sub = db.query(ExtractionField.document_id).filter(
            ExtractionField.tenant_id == tid,
            ExtractionField.name == "fournisseur",
            ExtractionField.value.ilike(like, escape="\\"),
        )
        q = q.filter(Document.id.in_(sub))
    if min_amount is not None or max_amount is not None:
        # Une seule requête (au lieu d'une par document) ; montants lus avec le même parseur que les règles
        ids = set()
        for doc_id, value in db.query(ExtractionField.document_id, ExtractionField.value).filter(
            ExtractionField.tenant_id == tid, ExtractionField.name == "montant_ttc"
        ):
            v = to_number(value)
            if v is None or (min_amount is not None and v < min_amount) or (max_amount is not None and v > max_amount):
                continue
            ids.add(doc_id)
        q = q.filter(Document.id.in_(ids))
    if has_anomalies is True:
        sub = db.query(Anomaly.document_id).filter(Anomaly.tenant_id == tid, Anomaly.resolved.is_(False))
        q = q.filter(Document.id.in_(sub))
    elif has_anomalies is False:
        sub = db.query(Anomaly.document_id).filter(Anomaly.tenant_id == tid, Anomaly.resolved.is_(False))
        q = q.filter(~Document.id.in_(sub))
    if search and search.strip():
        # Nom de fichier en sous-chaîne (colonne courte ; « facture.png » est un seul mot pour PostgreSQL)
        name_match = Document.filename.ilike(_like(search), escape="\\")
        tsq = _tsquery(search)
        if tsq:
            # Index GIN (migrate.py) : search_vector sur nom + texte OCR, expression identique sur les valeurs
            # de champs (configuration écrite en littéral : un paramètre empêcherait l'usage de l'index)
            cfg = literal_column(f"'{SEARCH_CONFIG}'::regconfig")
            query = func.to_tsquery(cfg, tsq)
            value_tsv = func.to_tsvector(cfg, func.coalesce(ExtractionField.value, literal_column("''")))
            sub = db.query(ExtractionField.document_id).filter(
                ExtractionField.tenant_id == tid, value_tsv.op("@@")(query)
            )
            q = q.filter(
                or_(literal_column("documents.search_vector").op("@@")(query), name_match, Document.id.in_(sub))
            )
        else:
            q = q.filter(name_match)
    hidden = doc_access.hidden_ids(db, tid, user)
    if hidden:  # documents sensibles : absents de la liste pour les rôles sans accès
        q = q.filter(Document.id.notin_(hidden))
    return q.order_by(Document.created_at.desc()).offset(skip).limit(limit).all()


@router.get("/types")
def document_types(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Types rencontrés dans ce tenant, y compris ceux reconnus par l'IA (filtres, règles métier)."""
    tid = require_tenant()
    hidden = doc_access.hidden_ids(db, tid, user)  # ni nombre ni type des documents sensibles pour ces rôles
    rows = (
        db.query(Document.doc_type, func.max(Document.doc_type_label), func.count(Document.id))
        .filter(Document.tenant_id == tid, Document.id.notin_(hidden))
        .group_by(Document.doc_type)
        .order_by(func.count(Document.id).desc())
    )
    return [{"type": t, "label": label, "count": n} for t, label, n in rows]


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _get(db, doc_id, user)


@router.get("/{doc_id}/file")
def get_file(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _get(db, doc_id, user)
    try:
        content = read_file(doc.stored_path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Fichier introuvable sur le disque") from None
    return Response(
        content,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(doc.filename)}"},
    )


@router.get("/{doc_id}/json")
def get_json(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return build_payload(_get(db, doc_id, user))


@router.get("/{doc_id}/lines")
def get_lines(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _get(db, doc_id, user)
    from app.features.extraction.lines import get_lines as _get_lines

    return _get_lines(db, doc.id)


@router.put("/{doc_id}/fields", response_model=DocumentDetail)
def update_fields(
    doc_id: UUID, body: FieldsUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))
):
    tid = require_tenant()
    doc = _get(db, doc_id, user)
    _not_busy(doc)
    if doc.status in ("valide", "integre"):
        raise HTTPException(status_code=409, detail="Document déjà validé : modification impossible")
    by_name = {f.name: f for f in doc.fields}
    changes: dict = {}
    for u in body.fields:
        new = u.value.strip()
        f = by_name.get(u.name)
        if f is None:
            f = ExtractionField(
                tenant_id=tid,
                document_id=doc.id,
                name=u.name,
                value="",
                original_value="",
                confidence=0.0,
                status="a_verifier",
            )
            db.add(f)
            by_name[u.name] = f
        if (f.value or "") != new:
            changes[u.name] = {"avant": f.value, "apres": new}
            f.value, f.status = new, "corrige"
    if changes:
        doc.had_corrections = True
        db.add(
            ValidationEvent(tenant_id=tid, document_id=doc.id, user_id=user.id, action="correction", details=changes)
        )
        log_action(db, user.id, "document.correction", "document", doc.id, {"champs": list(changes)})
    db.flush()
    db.expire(doc, ["fields"])
    refresh_anomalies(db, doc)
    db.commit()
    db.refresh(doc)
    if changes:  # contenu modifié : l'index vectoriel du document est mis à jour en arrière-plan
        _reindex(tid, doc.id)
    return doc


@router.post("/{doc_id}/validate", response_model=DocumentDetail)
def validate_doc(
    doc_id: UUID,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(*WRITE)),
):
    tid = require_tenant()
    doc = _get(db, doc_id, user)
    if doc.status != "a_valider":
        raise HTTPException(status_code=409, detail="Seuls les documents « à valider » peuvent être validés")
    if doc.escalated and user.role == "operateur":
        raise HTTPException(status_code=409, detail="Document escaladé : seul un superviseur peut le valider.")
    blocking = [a for a in doc.anomalies if not a.resolved and a.severity == "haute"]
    if blocking and user.role == "operateur":
        raise HTTPException(
            status_code=409,
            detail=(
                f"{len(blocking)} anomalie(s) critique(s) non résolue(s) : corrigez les champs, "
                "ou escaladez le document vers un superviseur."
            ),
        )
    for f in doc.fields:
        if f.status == "a_verifier":
            f.status = "ok"
    doc.status, doc.validated_at, doc.escalated = "valide", utcnow(), False
    db.add(
        ValidationEvent(
            tenant_id=tid,
            document_id=doc.id,
            user_id=user.id,
            action="validation",
            details={"anomalies_ignorees": len(blocking)},
        )
    )
    log_action(db, user.id, "document.validate", "document", doc.id, {"anomalies_ignorees": len(blocking)})
    db.commit()
    db.refresh(doc)
    background.add_task(push_to_integrations, doc.id)
    _reindex(tid, doc.id)
    if doc.had_corrections:
        background.add_task(reference_service.maybe_start_learning, tid)
    # Corrections humaines connues après validation : nouvelles suggestions de règles possibles (tâche de fond)
    from app.features.rules.suggestions import analyze_after_validation

    background.add_task(analyze_after_validation, tid, doc.id)
    return doc


@router.post("/{doc_id}/reject", response_model=DocumentDetail)
def reject(doc_id: UUID, body: RejectIn, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    doc = _get(db, doc_id, user)
    _not_busy(doc)
    if doc.status in ("valide", "integre"):
        raise HTTPException(status_code=409, detail="Document déjà validé")
    doc.status, doc.escalated = "rejete", False
    db.add(
        ValidationEvent(
            tenant_id=tid, document_id=doc.id, user_id=user.id, action="rejet", details={"motif": body.reason or ""}
        )
    )
    # Motif en texte libre : conservé dans l'historique du document (effaçable), pas dans l'audit inaltérable
    log_action(db, user.id, "document.reject", "document", doc.id, {"motif_renseigne": bool(body.reason)})
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/{doc_id}/reprocess", response_model=DocumentOut)
def reprocess(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles(*WRITE))):
    tid = require_tenant()
    doc = _get(db, doc_id, user)
    _not_busy(doc)
    if doc.status in ("valide", "integre"):
        raise HTTPException(status_code=409, detail="Document déjà validé")
    doc.status = "uploaded"
    db.add(ValidationEvent(tenant_id=tid, document_id=doc.id, user_id=user.id, action="retraitement", details={}))
    log_action(db, user.id, "document.reprocess", "document", doc.id)
    db.commit()
    jobs.enqueue(doc.id)
    return doc


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: UUID, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    doc = _get(db, doc_id, user)
    _not_busy(doc)
    if doc.doc_type in ACCOUNTING and doc.status in ("valide", "integre") and doc.validated_at:
        until = doc.validated_at + dt.timedelta(days=365 * settings.RETENTION_YEARS)
        if utcnow() < until:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Pièce comptable soumise à la conservation légale jusqu'au {until:%d/%m/%Y} : "
                    "suppression impossible."
                ),
            )
    path = doc.stored_path
    log_action(db, user.id, "document.delete", "document", doc.id, {"sha256": doc.sha256[:16]})
    db.delete(doc)
    db.commit()
    try:
        delete_file(path)
    except Exception:
        logging.getLogger("documind").exception("Fichier du document %s non supprimé du stockage", doc_id)
