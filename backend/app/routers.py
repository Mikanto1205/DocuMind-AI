"""Routeurs de toutes les fonctionnalités, montés sous /api par app.main."""

from fastapi import APIRouter  # pyright: ignore[reportMissingImports]

from app.features.anomalies.fraud_router import router as fraud_router
from app.features.anomalies.router import router as anomalies_router
from app.features.assistant.router import router as assistant_router
from app.features.audit.integrity_router import router as integrity_router
from app.features.audit.router import router as audit_router
from app.features.auth.router import router as auth_router
from app.features.bank.router import router as bank_router
from app.features.contracts.router import router as contracts_router
from app.features.dashboard.router import router as dashboard_router
from app.features.dashboard.savings_router import router as savings_router
from app.features.deliveries.router import router as deliveries_router
from app.features.documents.preview_router import router as preview_router
from app.features.documents.router import router as documents_router
from app.features.exceptions.router import router as exceptions_router
from app.features.finance.router import router as finance_router
from app.features.hr.router import router as hr_router
from app.features.insights.alerts_router import router as alerts_router
from app.features.insights.router import router as insights_router
from app.features.integrations.router import router as integrations_router
from app.features.notifications.router import router as notifications_router
from app.features.purchases.router import router as purchases_router
from app.features.quality.router import router as quality_router
from app.features.rules.router import router as rules_router
from app.features.system.router import router as system_router
from app.features.users.router import router as users_router

ROUTERS: tuple[APIRouter, ...] = (
    auth_router,
    documents_router,
    preview_router,
    exceptions_router,
    dashboard_router,
    anomalies_router,
    users_router,
    rules_router,
    audit_router,
    integrations_router,
    insights_router,
    assistant_router,
    quality_router,
    integrity_router,
    bank_router,
    savings_router,
    alerts_router,
    fraud_router,
    system_router,
    notifications_router,
    finance_router,
    contracts_router,
    hr_router,
    purchases_router,
    deliveries_router,
)
