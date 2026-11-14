"""Registre des modèles : importe ceux de toutes les fonctionnalités pour que SQLAlchemy connaisse chaque table
(create_all, relations déclarées par leur nom). À importer une fois au démarrage (API, worker, tests)."""

from app.features.anomalies.models import Anomaly
from app.features.assistant.models import (
    Conversation,
    ConversationDocument,
    ConversationMessage,
    DocumentEmbedding,
)
from app.features.audit.models import AuditLog, AuditSeal
from app.features.documents.models import Document, DocumentComment, DocumentLine, ExtractionField, ValidationEvent
from app.features.extraction.models import FieldAlias
from app.features.insights.models import LearningEvent
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.notifications.models import Notification
from app.features.quality.models import ReferenceCase, ReferenceRun
from app.features.rules.models import BusinessRule
from app.features.users.models import Tenant, User

__all__ = [
    "Anomaly",
    "AuditLog",
    "AuditSeal",
    "BusinessRule",
    "Conversation",
    "ConversationDocument",
    "ConversationMessage",
    "Document",
    "DocumentComment",
    "DocumentEmbedding",
    "DocumentLine",
    "ExtractionField",
    "FieldAlias",
    "Integration",
    "IntegrationDelivery",
    "LearningEvent",
    "Notification",
    "ReferenceCase",
    "ReferenceRun",
    "Tenant",
    "User",
    "ValidationEvent",
]
