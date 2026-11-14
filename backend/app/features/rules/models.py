from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.orm import PublicId


class BusinessRule(PublicId, Base):
    __tablename__ = "business_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    doc_type: Mapped[str] = mapped_column(String(60), default="*")
    field: Mapped[str] = mapped_column(String(60))
    operator: Mapped[str] = mapped_column(String(15))
    value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    severity: Mapped[str] = mapped_column(String(10), default="moyenne")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
