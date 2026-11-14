from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_owned, require_roles
from app.core.tenant_context import require_tenant
from app.features.audit.service import log_action
from app.features.rules.models import BusinessRule
from app.features.rules.schemas import RuleIn, RuleOut, RuleToggle
from app.features.users.models import User

router = APIRouter(prefix="/rules", tags=["rules"])


@router.get("", response_model=list[RuleOut])
def list_rules(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "superviseur"))):
    tid = require_tenant()
    return db.query(BusinessRule).filter(BusinessRule.tenant_id == tid).order_by(BusinessRule.id).all()


@router.post("", response_model=RuleOut, status_code=201)
def create_rule(body: RuleIn, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    tid = require_tenant()
    rule = BusinessRule(tenant_id=tid, **body.model_dump())
    db.add(rule)
    db.flush()
    log_action(db, admin.id, "rule.create", "rule", rule.id, {"name": rule.name})
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/{rule_id}", response_model=RuleOut)
def toggle_rule(
    rule_id: UUID, body: RuleToggle, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))
):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    rule.active = body.active
    log_action(db, admin.id, "rule.toggle", "rule", rule.id, {"active": body.active})
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    rule = get_owned(db, BusinessRule, rule_id, "Règle introuvable")
    log_action(db, admin.id, "rule.delete", "rule", rule.id, {"name": rule.name})
    db.delete(rule)
    db.commit()
