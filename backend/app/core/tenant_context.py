"""Contexte multi-tenant : stocke le tenant_id courant dans un ContextVar."""

import contextvars
from contextlib import contextmanager

_current_tenant: contextvars.ContextVar[int | None] = contextvars.ContextVar("tenant_id", default=None)


def set_tenant(tenant_id: int | None) -> None:
    _current_tenant.set(tenant_id)


def get_tenant() -> int | None:
    return _current_tenant.get()


def require_tenant() -> int:
    """Retourne le tenant courant ou lève une erreur."""
    t = _current_tenant.get()
    if t is None:
        raise RuntimeError("Aucun tenant dans le contexte (middleware non appliqué ?)")
    return t


def clear_tenant() -> None:
    _current_tenant.set(None)


@contextmanager
def tenant_scope(tenant_id: int | None):
    """Pour les threads de fond (jobs, ingestion, envois) : fixe le tenant le temps d'un traitement."""
    token = _current_tenant.set(tenant_id)
    try:
        yield
    finally:
        _current_tenant.reset(token)


def default_tenant_id(db) -> int:
    """Tenant de l'ingestion sans utilisateur (dossier surveillé, e-mail) : DEFAULT_TENANT_SLUG."""
    from app.core.config import settings
    from app.features.users.models import Tenant

    tenant = db.query(Tenant).filter(Tenant.slug == settings.DEFAULT_TENANT_SLUG, Tenant.is_active.is_(True)).first()
    if tenant is None:
        raise RuntimeError(f"Tenant par défaut « {settings.DEFAULT_TENANT_SLUG} » introuvable ou inactif")
    return tenant.id
