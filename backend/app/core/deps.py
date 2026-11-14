from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_token
from app.core.tenant_context import require_tenant
from app.features.users.models import Tenant, User

oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
INVALID = HTTPException(status_code=401, detail="Jeton invalide ou expiré", headers={"WWW-Authenticate": "Bearer"})


def get_current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_token(token)
        user = db.query(User).filter(User.uuid == UUID(payload["sub"])).first()  # sub : identifiant public
    except (jwt.PyJWTError, KeyError, ValueError, TypeError, AttributeError):
        raise INVALID from None
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Utilisateur inactif ou introuvable")
    # Le tenant du jeton (utilisé par TenantMiddleware pour filtrer les données) doit être celui de l'utilisateur
    if payload.get("tenant") != user.tenant_id:
        raise INVALID
    if not db.query(Tenant.is_active).filter(Tenant.id == user.tenant_id).scalar():
        raise HTTPException(status_code=403, detail="Organisation désactivée")
    return user


def get_owned[T](db: Session, model: type[T], uid: UUID, detail: str = "Élément introuvable") -> T:
    """Objet désigné par son identifiant public (UUID), dans le tenant courant ; 404 sinon (cloisonnement)."""
    obj = db.query(model).filter(model.uuid == uid, model.tenant_id == require_tenant()).first()
    if obj is None:
        raise HTTPException(status_code=404, detail=detail)
    return obj


def require_roles(*roles: str):
    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Accès refusé pour votre rôle")
        return user

    return checker
