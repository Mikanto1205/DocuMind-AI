"""Registre des modèles : importe ceux de toutes les fonctionnalités pour que SQLAlchemy connaisse chaque table
(create_all, relations déclarées par leur nom). À importer une fois au démarrage (API, worker, tests)."""

from app.features.anomalies.models import Anomaly
from app.features.assistant.models import (
    Conversation,
    ConversationDocument,
    ConversationMessage,
    DocumentChunk,
    DocumentEmbedding,
    DocumentIndexState,
    EmbeddingConfig,
    VectorIndexRun,
    VectorSearchFeedback,
)
from app.features.audit.models import AuditLog, AuditSeal
from app.features.contracts.models import ContractAnalysis
from app.features.documents.models import Document, DocumentComment, DocumentLine, ExtractionField, ValidationEvent
from app.features.extraction.models import AIConfiguration, FieldAlias
from app.features.insights.models import LearningEvent
from app.features.integrations.models import ErpTemplate, Integration, IntegrationDelivery
from app.features.notifications.models import Notification
from app.features.purchases.models import PurchaseAnomalyState, PurchaseLink
from app.features.quality.models import FinetuneExport, ReferenceCase, ReferenceRun
from app.features.rules.models import BusinessRule
from app.features.users.models import Tenant, User

__all__ = [
    "AIConfiguration",
    "Anomaly",
    "AuditLog",
    "AuditSeal",
    "BusinessRule",
    "ContractAnalysis",
    "Conversation",
    "ConversationDocument",
    "ConversationMessage",
    "Document",
    "DocumentComment",
    "DocumentChunk",
    "DocumentEmbedding",
    "DocumentIndexState",
    "EmbeddingConfig",
    "DocumentLine",
    "ExtractionField",
    "FieldAlias",
    "Integration",
    "IntegrationDelivery",
    "ErpTemplate",
    "LearningEvent",
    "Notification",
    "PurchaseAnomalyState",
    "PurchaseLink",
    "ReferenceCase",
    "ReferenceRun",
    "FinetuneExport",
    "Tenant",
    "User",
    "ValidationEvent",
    "VectorIndexRun",
    "VectorSearchFeedback",
]
