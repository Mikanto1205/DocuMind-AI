import logging
import secrets

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.migrate import DEFAULT_TENANT_NAME
from app.core.security import hash_password
from app.features.integrations.models import Integration
from app.features.rules.models import BusinessRule
from app.features.users.models import Tenant, User

log = logging.getLogger("documind.seed")

# Comptes de démonstration : créés uniquement hors production (mots de passe publics)
DEMO_USERS = [
    ("admin@documind.mg", "Jean Rakoto", "Admin123!", "admin"),
    ("superviseur@documind.mg", "Hery Randria", "Super123!", "superviseur"),
    ("operateur@documind.mg", "Lalao Rasoa", "Oper123!", "operateur"),
    ("auditeur@documind.mg", "Mamy Andry", "Audit123!", "auditeur"),
]


def _get_or_create_default_tenant(db: Session) -> Tenant:
    tenant = db.query(Tenant).filter(Tenant.slug == settings.DEFAULT_TENANT_SLUG).first()
    if tenant is None:
        tenant = Tenant(name=DEFAULT_TENANT_NAME, slug=settings.DEFAULT_TENANT_SLUG, is_active=True)
        db.add(tenant)
        db.flush()  # garantit tenant.id sans commit
    return tenant


def _first_users(db: Session, tenant: Tenant) -> None:
    if not settings.is_production:
        for email, name, pwd, role in DEMO_USERS:
            db.add(
                User(tenant_id=tenant.id, email=email, full_name=name, hashed_password=hash_password(pwd), role=role)
            )
        log.warning("Comptes de démonstration créés : à ne jamais utiliser en production")
        return
    # Production : un seul administrateur, mot de passe aléatoire affiché une fois, à changer immédiatement
    pwd = secrets.token_urlsafe(18)
    db.add(
        User(
            tenant_id=tenant.id,
            email="admin@documind.local",
            full_name="Administrateur",
            hashed_password=hash_password(pwd),
            role="admin",
        )
    )
    log.warning(
        "Compte initial admin@documind.local créé, mot de passe provisoire : %s (changez-le dès la première connexion)",
        pwd,
    )


def seed(db: Session) -> None:
    tenant = _get_or_create_default_tenant(db)

    if db.query(User).count() == 0:
        _first_users(db, tenant)

    if db.query(BusinessRule).count() == 0:
        db.add_all(
            [
                BusinessRule(
                    tenant_id=tenant.id,
                    name="Seuil de validation facture",
                    doc_type="facture",
                    field="montant_ttc",
                    operator="lte",
                    value="50000000",
                    severity="moyenne",
                ),
                BusinessRule(
                    tenant_id=tenant.id,
                    name="Format du numéro de facture",
                    doc_type="facture",
                    field="numero_facture",
                    operator="regex",
                    value=r"[A-Za-z0-9\-/_.]{3,40}",
                    severity="moyenne",
                ),
            ]
        )

    if db.query(Integration).count() == 0:
        db.add_all(
            [
                Integration(tenant_id=tenant.id, name="ERP", kind="erp", enabled=False),
                Integration(tenant_id=tenant.id, name="CRM", kind="crm", enabled=False),
                Integration(tenant_id=tenant.id, name="Webhook", kind="webhook", enabled=False),
            ]
        )

    db.commit()
