"""Accès aux documents sensibles selon le rôle (réutilise les règles existantes, aucun nouveau rôle).

- Document sensible : `integrations.delivery.is_sensitive` (CV, bulletins de paie, relevés bancaires, attestations,
  ordres de virement, notes de frais, et tout document reconnu comme RH par la taxonomie RH).
- Rôles autorisés : `hr.service.SEE_PEOPLE` (administrateur, superviseur), comme pour les données nominatives RH.
- Pour les autres rôles, un document sensible n'existe pas : liste filtrée, accès direct → 404 (comme un document
  d'un autre espace), et l'assistant ne peut ni le chercher, ni le lire, ni le citer (`hidden_scope`)."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from fastapi import HTTPException
from sqlalchemy import event, func
from sqlalchemy.orm import Session, with_loader_criteria

from app.features.documents.models import Document, ExtractionField
from app.features.users.models import User

NOT_FOUND = "Document introuvable"
TITLE_FIELDS = ("objet", "intitule", "titre", "type_de_document")  # champs lus par la taxonomie RH


def can_see_sensitive(user: User) -> bool:
    from app.features.hr.service import SEE_PEOPLE

    return user.role in SEE_PEOPLE


def is_sensitive(doc: Document) -> bool:
    from app.features.integrations.delivery import is_sensitive as sensitive

    return sensitive(doc)


def ensure_access(user: User, doc: Document) -> Document:
    """404 si le document est sensible et que le rôle n'y a pas accès (aucun indice sur son existence)."""
    if not can_see_sensitive(user) and is_sensitive(doc):
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return doc


def hidden_ids(db: Session, tid: int, user: User) -> frozenset[int]:
    """Documents de l'espace que ce rôle ne doit pas voir (vide pour administrateur et superviseur)."""
    if can_see_sensitive(user):
        return frozenset()
    from app.features.hr import taxonomy
    from app.features.integrations.delivery import SENSITIVE_TYPES

    rows = (
        db.query(
            Document.id,
            Document.doc_type,
            Document.doc_type_label,
            Document.filename,
            func.substr(func.coalesce(Document.ocr_text, ""), 1, 3000),
        )
        .filter(Document.tenant_id == tid)
        .execution_options(documind_all_documents=True)  # le calcul du périmètre doit voir tous les documents
        .all()
    )
    titles: dict[int, dict] = {}
    for doc_id, name, value in (
        db.query(ExtractionField.document_id, ExtractionField.name, ExtractionField.value)
        .filter(ExtractionField.tenant_id == tid, ExtractionField.name.in_(TITLE_FIELDS))
        .execution_options(documind_all_documents=True)
    ):
        titles.setdefault(doc_id, {})[name] = value
    hidden = set()
    for doc_id, doc_type, label, filename, text in rows:
        if doc_type in SENSITIVE_TYPES or taxonomy.classify(
            doc_type, label, filename, text or "", titles.get(doc_id, {})
        ):
            hidden.add(doc_id)
    return frozenset(hidden)


# ─── Périmètre de l'assistant : les documents interdits disparaissent de TOUTES ses requêtes ───
# Critère ajouté à chaque SELECT de la session tant que le périmètre est actif (documents, champs, fragments
# indexés, vecteurs, lignes, anomalies, documents joints aux conversations) : la recherche lexicale, vectorielle,
# hybride, les calculs et le contexte envoyé au modèle ne peuvent pas les atteindre. Hors périmètre : sans effet.
_HIDDEN: ContextVar[frozenset[int] | None] = ContextVar("documind_hidden_documents", default=None)


def _criteria(hidden: tuple[int, ...]) -> list:
    from app.features.anomalies.models import Anomaly
    from app.features.assistant.models import ConversationDocument, DocumentChunk, DocumentEmbedding
    from app.features.documents.models import DocumentLine

    opts = [with_loader_criteria(Document, lambda cls: cls.id.notin_(hidden), include_aliases=True)]
    for model in (ExtractionField, DocumentChunk, DocumentEmbedding, DocumentLine, Anomaly, ConversationDocument):
        opts.append(with_loader_criteria(model, lambda cls: cls.document_id.notin_(hidden), include_aliases=True))
    return opts


@event.listens_for(Session, "do_orm_execute")
def _hide_documents(state) -> None:
    hidden = _HIDDEN.get()
    if hidden and state.is_select and not state.execution_options.get("documind_all_documents"):
        state.statement = state.statement.options(*_criteria(tuple(sorted(hidden))))


MARK_MIN = 5  # repère trop court (« scan », « cv ») : ignoré, pour ne pas masquer des messages ordinaires


def hidden_marks(db: Session, tid: int, user: User) -> tuple[set[str], frozenset[str]]:
    """Documents masqués pour ce rôle : leurs identifiants publics (sources citées) et des repères textuels
    (nom de fichier, nom de la personne concernée, via `hr.people.NAME_FIELDS`) pour reconnaître un message
    qui en parle sans les citer. Aucun repère n'est renvoyé au client : ils servent seulement à décider."""
    hidden = hidden_ids(db, tid, user)
    if not hidden:
        return set(), frozenset()
    from app.features.hr.people import NAME_FIELDS

    uuids, marks = set(), set()
    docs = db.query(Document.uuid, Document.filename).filter(Document.id.in_(hidden))
    for uid, filename in docs.execution_options(documind_all_documents=True):
        uuids.add(str(uid))
        marks |= {filename, filename.rsplit(".", 1)[0]}
    names = db.query(ExtractionField.value).filter(
        ExtractionField.document_id.in_(hidden), ExtractionField.name.in_(NAME_FIELDS)
    )
    marks |= {v for (v,) in names.execution_options(documind_all_documents=True)}
    keep = (" ".join(m.split()).casefold() for m in marks if m)
    return uuids, frozenset(m for m in keep if len(m) >= MARK_MIN and not m.isdigit())


def hidden_uuids(db: Session, tid: int, user: User) -> set[str]:
    """Identifiants publics des documents masqués pour ce rôle (pour masquer les réponses qui les citent)."""
    return hidden_marks(db, tid, user)[0]


def mentions(text: str | None, marks: frozenset[str]) -> bool:
    """Le texte nomme-t-il un document masqué (nom de fichier ou personne concernée) ?"""
    if not marks or not text:
        return False
    flat = " ".join(text.split()).casefold()
    return any(m in flat for m in marks)


@contextmanager
def hidden_scope(db: Session, tid: int, user: User) -> Iterator[frozenset[int]]:
    """Active le filtre pour la durée d'une requête de l'assistant ; renvoie les documents masqués."""
    hidden = hidden_ids(db, tid, user)
    token = _HIDDEN.set(hidden or None)
    try:
        yield hidden
    finally:
        _HIDDEN.reset(token)
