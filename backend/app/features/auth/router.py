import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import create_access_token, login_throttle, verify_password
from app.features.audit.service import log_action, pseudonym
from app.features.auth.schemas import Token
from app.features.users.models import Tenant, User
from app.features.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger("documind.auth")
# Plusieurs postes peuvent partager une IP (proxy d'entreprise) : seuil plus large que par compte
IP_FACTOR = 4


@router.post("/login", response_model=Token)
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    email = form.username.strip().lower()[:255]
    ip = request.client.host if request.client else "inconnue"
    keys = (("user:" + email, settings.LOGIN_MAX_ATTEMPTS), ("ip:" + ip, settings.LOGIN_MAX_ATTEMPTS * IP_FACTOR))
    wait = max(login_throttle.retry_after(k, limit) for k, limit in keys)
    if wait:
        log.warning("Connexion bloquée (trop d'échecs) pour %s depuis %s", email, ip)
        raise HTTPException(
            status_code=429,
            detail="Trop de tentatives : réessayez dans quelques minutes.",
            headers={"Retry-After": str(wait)},
        )

    user = db.query(User).filter(func.lower(User.email) == email).first()
    tenant_ok = bool(user and db.query(Tenant.is_active).filter(Tenant.id == user.tenant_id).scalar())
    # verify_password est appelé même sans utilisateur : même durée de réponse (pas d'énumération des comptes)
    if (
        not verify_password(form.password, user.hashed_password if user else None)
        or not user
        or not user.is_active
        or not tenant_ok
    ):
        login_throttle.failure(*(k for k, _ in keys))
        log.warning("Échec de connexion pour %s depuis %s", email, ip)
        if user:
            log_action(db, None, "auth.login_failed", "user", user.id, {"ip": pseudonym(ip)}, tenant_id=user.tenant_id)
            db.commit()
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    login_throttle.success(*(k for k, _ in keys))
    # Journal inaltérable : ni e-mail ni IP en clair (RGPD), le compte est désigné par son identifiant
    log_action(
        db, user.id, "auth.login", "user", user.id, {"role": user.role, "ip": pseudonym(ip)}, tenant_id=user.tenant_id
    )
    db.commit()

    # ✅ FIX : On injecte l'ID numérique avant de valider le schéma UserOut
    user.db_id = user.id

    return Token(
        access_token=create_access_token(str(user.uuid), user.role, user.tenant_id),
        user=UserOut.model_validate(user)
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    # ✅ FIX : On injecte l'ID numérique ici aussi au cas où le frontend appelle /me
    user.db_id = user.id
    return user
