"""Authentification : mots de passe (bcrypt), jetons JWT, limitation des tentatives (OWASP A07, ISO 27001 A.8.5)."""

import datetime as dt
import re
import threading
import time
import uuid

import bcrypt
import jwt

from app.core.config import settings

ALGORITHM = "HS256"
# Haché factice : la vérification coûte le même temps que l'utilisateur existe ou non (pas d'énumération)
_DUMMY_HASH = bcrypt.hashpw(b"documind-dummy-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), (hashed or _DUMMY_HASH).encode()) and hashed is not None
    except ValueError:
        return False


def check_password_policy(password: str) -> None:
    """Longueur minimale + trois familles de caractères sur quatre. Lève ValueError sinon."""
    if len(password) < settings.PASSWORD_MIN_LENGTH:
        raise ValueError(f"Mot de passe trop court ({settings.PASSWORD_MIN_LENGTH} caractères minimum)")
    if len(password.encode()) > 72:
        raise ValueError("Mot de passe trop long (72 octets maximum)")
    families = sum(bool(re.search(p, password)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    if families < 3:
        raise ValueError(
            "Le mot de passe doit mêler au moins trois types de caractères (minuscules, majuscules, chiffres, symboles)"
        )


def create_access_token(sub: str, role: str, tenant_id: int | None = None) -> str:
    """Crée un JWT avec sub, role, tenant, iat, exp et un identifiant unique (jti)."""
    now = dt.datetime.now(dt.UTC)
    payload = {
        "sub": sub,
        "role": role,
        "iat": now,
        "jti": uuid.uuid4().hex,
        "exp": now + dt.timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    if tenant_id is not None:
        payload["tenant"] = tenant_id
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM], options={"require": ["exp", "sub", "iat"]})


class LoginThrottle:
    """Verrouillage temporaire après N échecs pour un même identifiant ou une même adresse IP.
    En mémoire : suffisant pour une instance ; derrière plusieurs instances, utiliser un stockage partagé."""

    def __init__(self) -> None:
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        window = settings.LOGIN_LOCKOUT_MINUTES * 60
        hits = [t for t in self._fails.get(key, []) if now - t < window]
        if hits:
            self._fails[key] = hits
        else:
            self._fails.pop(key, None)
        return hits

    def retry_after(self, key: str, limit: int) -> int:
        """Secondes avant nouvel essai pour cette clé (0 si autorisé)."""
        now = time.time()
        with self._lock:
            hits = self._recent(key, now)
            if len(hits) < limit:
                return 0
            return int(settings.LOGIN_LOCKOUT_MINUTES * 60 - (now - hits[-limit])) + 1

    def failure(self, *keys: str) -> None:
        now = time.time()
        with self._lock:
            for k in keys:
                self._fails.setdefault(k, []).append(now)

    def success(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._fails.pop(k, None)


login_throttle = LoginThrottle()
