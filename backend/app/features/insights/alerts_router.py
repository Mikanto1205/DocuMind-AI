from fastapi import APIRouter, Depends  # type: ignore
from sqlalchemy.orm import Session  # type: ignore

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.tenant_context import require_tenant
from app.features.insights import cashflow as cashflow_service
from app.features.users.models import User

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("/cashflow")
def cashflow(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "superviseur", "auditeur"))):
    require_tenant()  # Vérifie le contexte, même si le service filtre déjà
    return cashflow_service.compute(db)
