import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.orm import utcnow
from app.core.security import hash_password
from app.core.tenant_context import require_tenant
from app.features.audit.models import AuditLog
from app.features.audit.service import log_action
from app.features.documents.models import Document, DocumentComment, ValidationEvent
from app.features.users.models import User
from app.features.users.schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])
ANON_DOMAIN = "@anonyme.invalid"  # domaine réservé (RFC 2606) : aucune adresse réelle possible


# ✅ FIX : On retire response_model=list[UserOut] pour contourner Pydantic
@router.get("")
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    tid = require_tenant()
    users = db.query(User).filter(User.tenant_id == tid).order_by(User.id).all()

    # ✅ On renvoie un dictionnaire brut avec "id" qui contient l'ID NUMÉRIQUE
    # et "uuid" pour garder l'identifiant public (au cas où le front en a besoin)
    return [
        {
            "id": u.id,           # 👈 L'ID numérique (ex: 4) que le frontend attend
            "uuid": str(u.uuid),  # L'UUID (si besoin)
            "db_id": u.id,        # (Optionnel, pour être sûr)
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
        }
        for u in users
    ]


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    tid = require_tenant()
    email = body.email.lower()
    # Unicité globale : la connexion se fait par e-mail seul, un doublon entre tenants serait ambigu
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=409, detail="Cette adresse e-mail existe déjà")
    user = User(
        tenant_id=tid,
        email=email,
        full_name=body.full_name,
        role=body.role,
        hashed_password=hash_password(body.password),
    )
    db.add(user)
    db.flush()
    log_action(db, admin.id, "user.create", "user", user.id, {"role": body.role})
    db.commit()
    db.refresh(user)

    # ✅ FIX : On injecte "db_id" avant de renvoyer
    user.db_id = user.id
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: UUID, body: UserUpdate, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    tid = require_tenant()
    user = _get(db, user_id, tid)
    if _anonymized(user):
        raise HTTPException(status_code=409, detail="Compte anonymisé : il ne peut plus être modifié")
    if user.id == admin.id and (body.is_active is False or (body.role and body.role != "admin")):
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas retirer vos propres droits")
    changes = {}
    if body.email is not None and body.email.lower() != user.email:
        email = body.email.lower()
        if db.query(User).filter(func.lower(User.email) == email, User.id != user.id).first():
            raise HTTPException(status_code=409, detail="Cette adresse e-mail existe déjà")
        user.email, changes["email"] = email, "modifié"
    if body.full_name is not None and body.full_name != user.full_name:
        user.full_name, changes["nom"] = body.full_name, "modifié"
    if body.role is not None:
        user.role = changes["role"] = body.role
    if body.is_active is not None:
        user.is_active = changes["is_active"] = body.is_active
    if body.password:
        user.hashed_password = hash_password(body.password)
        changes["password"] = "modifié"
    log_action(db, admin.id, "user.update", "user", user.id, changes)
    db.commit()
    db.refresh(user)

    # ✅ FIX : On injecte "db_id" avant de renvoyer
    user.db_id = user.id
    return user


# ───────── RGPD : droit d'accès (art. 15) et droit à l'effacement (art. 17) ─────────
def _get(db: Session, user_id: UUID, tid: int) -> User:
    return get_owned(db, User, user_id, "Utilisateur introuvable")


def _anonymized(user: User) -> bool:
    return user.email.endswith(ANON_DOMAIN)


def _iso(d) -> str | None:
    return d.isoformat() if d else None


@router.get("/{user_id}/export")
def export_user(user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    """Toutes les données personnelles rattachées à l'utilisateur, en JSON (droit d'accès)."""
    tid = require_tenant()
    user = _get(db, user_id, tid)
    docs = (
        db.query(Document)
        .filter(Document.tenant_id == tid, Document.uploaded_by == user.id)
        .order_by(Document.id)
        .all()
    )
    data = {
        "format": "documind-rgpd-export/1",
        "genere_le": _iso(utcnow()),
        "profil": {
            "id": str(user.uuid),
            "email": user.email,
            "nom": user.full_name,
            "role": user.role,
            "actif": user.is_active,
            "cree_le": _iso(user.created_at),
        },
        "documents_importes": [
            {
                "id": str(d.uuid),
                "fichier": d.filename,
                "type": d.doc_type,
                "statut": d.status,
                "importe_le": _iso(d.created_at),
            }
            for d in docs
        ],
        "documents_assignes": [
            str(i)
            for (i,) in db.query(Document.uuid)
            .filter(Document.tenant_id == tid, Document.assigned_to == user.id)
            .order_by(Document.id)
        ],
        "actions_de_validation": [
            {"document_id": str(e.document.uuid), "action": e.action, "details": e.details, "le": _iso(e.created_at)}
            for e in db.query(ValidationEvent)
            .filter(ValidationEvent.tenant_id == tid, ValidationEvent.user_id == user.id)
            .order_by(ValidationEvent.id)
        ],
        "commentaires": [
            {"document_id": str(c.document.uuid), "type": c.kind, "texte": c.text, "le": _iso(c.created_at)}
            for c in db.query(DocumentComment)
            .filter(DocumentComment.tenant_id == tid, DocumentComment.user_id == user.id)
            .order_by(DocumentComment.id)
        ],
        "journal_audit": [
            {
                "id": a.id,
                "action": a.action,
                "objet": a.entity,
                "objet_id": a.entity_id,
                "details": a.details,
                "le": a.ts,
            }
            for a in db.query(AuditLog)
            .filter(AuditLog.tenant_id == tid, AuditLog.user_id == user.id)
            .order_by(AuditLog.id)
        ],
    }
    log_action(db, admin.id, "user.export", "user", user.id, {"documents": len(docs)})
    db.commit()
    return JSONResponse(
        data, headers={"Content-Disposition": f"attachment; filename=rgpd_utilisateur_{user.uuid}.json"}
    )


@router.post("/{user_id}/anonymize", response_model=UserOut)
def anonymize_user(user_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    """Effacement : identité remplacée, connexion impossible. Le compte reste comme pseudonyme pour que
    l'historique des documents et la chaîne d'audit (inaltérable, obligation de traçabilité) restent cohérents."""
    tid = require_tenant()
    user = _get(db, user_id, tid)
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas anonymiser votre propre compte")
    if _anonymized(user):
        raise HTTPException(status_code=409, detail="Ce compte est déjà anonymisé")
    if (
        user.role == "admin"
        and not db.query(User)
        .filter(User.tenant_id == tid, User.role == "admin", User.is_active.is_(True), User.id != user.id)
        .first()
    ):
        raise HTTPException(status_code=409, detail="Impossible d'anonymiser le dernier administrateur actif")
    user.email = f"anonyme-{user.uuid}{ANON_DOMAIN}"
    user.full_name = f"Utilisateur supprimé {str(user.uuid)[:8]}"
    user.hashed_password = hash_password(secrets.token_urlsafe(32))  # mot de passe inconnu de tous
    user.is_active = False
    log_action(db, admin.id, "user.anonymize", "user", user.id, {})
    db.commit()
    db.refresh(user)

    # ✅ FIX : On injecte "db_id" avant de renvoyer
    user.db_id = user.id
    return user
