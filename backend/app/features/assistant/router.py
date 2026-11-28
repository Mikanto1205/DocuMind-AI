import datetime as dt
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.assistant import conversations as conversation_service
from app.features.assistant import service as rag_service
from app.features.assistant.models import Conversation
from app.features.assistant.schemas import AskIn, AttachIn, ConversationCreate, ConversationUpdate
from app.features.audit.service import log_action
from app.features.documents.access import hidden_scope
from app.features.users.models import User

router = APIRouter(prefix="/assistant", tags=["assistant"])
CurrentUser = Annotated[User, Depends(get_current_user)]
DB = Annotated[Session, Depends(get_db)]


def _audit(db: Session, user: User, action: str, details: dict) -> None:
    """Métadonnées seulement (identifiants, longueurs) : jamais le texte des échanges."""
    log_action(db, user.id, action, "assistant", None, details)


def _answer(db: Session, conv: Conversation | None, question: str, upto: int | None = None) -> dict:
    turns, previous = conversation_service.history(conv, upto)
    attached = conversation_service.attached_ids(db, conv)
    recent = conversation_service.recent_ids(db, conv, upto)
    return rag_service.answer(db, question, turns=turns, previous=previous, attached=attached, recent=recent)


# ------------------------------------------------------------------ échanges


@router.post("/ask")
def ask(body: AskIn, db: DB, user: CurrentUser):
    conv = conversation_service.owned(db, user, body.conversation_id) if body.conversation_id else None
    question = body.question.strip()
    with hidden_scope(db, require_tenant(), user):  # documents interdits : ni cherchés, ni lus, ni cités
        result = _answer(db, conv, question)
        conv = conversation_service.record(db, user, conv, question, result)
    _audit(db, user, "assistant.ask", {"longueur": len(body.question), "conversation": str(conv.uuid),
                                        "intention": result.get("intent"), "methode": result.get("method"),
                                        "sources": [s["id"] for s in result.get("sources", [])]})  # fmt: skip
    db.commit()
    return {**result, "conversation": {"id": conv.uuid, "title": conv.title}}


@router.get("/capabilities")
def capabilities(db: DB, user: CurrentUser):
    """Méthodes de recherche disponibles pour l'organisation : la page l'indique sans détail technique."""
    from app.features.assistant import embeddings as embedding_service
    from app.features.extraction import llm_guard

    tid = require_tenant()
    vector = embedding_service.enabled(tid)
    states = embedding_service.index_states(db, tid)["counts"] if vector else None
    return {
        "lexical": True,
        "vector": vector,
        "index": states,
        "generation": bool(settings.GROQ_API_KEY) and llm_guard.effective_mode() != "coupe",
    }


@router.post("/conversations/{conversation_id}/regenerate")
def regenerate(conversation_id: UUID, db: DB, user: CurrentUser):
    """Nouvelle réponse à la dernière question, avec le même contexte que la première fois ; remplace l'ancienne."""
    conv = conversation_service.owned(db, user, conversation_id)
    index, question, answer_msg = conversation_service.last_exchange(conv)
    with hidden_scope(db, require_tenant(), user):
        result = _answer(db, conv, question.text, upto=index)
        conversation_service.replace_answer(db, conv, answer_msg, result)
    _audit(db, user, "assistant.regenerate", {"conversation": str(conv.uuid)})
    db.commit()
    return {**result, "conversation": {"id": conv.uuid, "title": conv.title}}


# ------------------------------------------------------------------ conversations


@router.get("/conversations")
def list_conversations(
    db: DB,
    user: CurrentUser,
    search: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal["toutes", "recentes", "epinglees", "archivees", "partagees"] = "toutes",
    days: Annotated[int | None, Query(ge=1, le=366)] = None,
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=conversation_service.MAX_PAGE_SIZE)] = 20,
):
    """Historique filtré et paginé, avec les effectifs de chaque filtre. Période : `days` glissants depuis
    maintenant (1 = aujourd'hui), ou `start_date` / `end_date` inclus."""
    since = until = None
    if days == 1:
        since = dt.datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    elif days:
        since = utcnow() - dt.timedelta(days=days)
    elif start_date or end_date:
        if start_date and end_date and end_date < start_date:
            raise HTTPException(status_code=422, detail="La date de fin doit suivre la date de début")
        tz = dt.datetime.now().astimezone().tzinfo
        since = dt.datetime.combine(start_date, dt.time.min, tz) if start_date else None
        until = dt.datetime.combine(end_date + dt.timedelta(days=1), dt.time.min, tz) if end_date else None
    with hidden_scope(db, require_tenant(), user):
        out = conversation_service.list_for(db, user, search=search, status=status, since=since, until=until,
                                            page=page, size=size)  # fmt: skip
        return {**out, "counts": conversation_service.counters(db, user)}


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationCreate, db: DB, user: CurrentUser):
    """Conversation vide (pour y joindre des documents avant la première question)."""
    conv = conversation_service.create(db, user, body.title)
    if body.document_ids:
        with hidden_scope(db, require_tenant(), user):  # un document interdit ne peut pas être joint
            conversation_service.attach(db, conv, body.document_ids)
    _audit(db, user, "assistant.conversation_create", {"conversation": str(conv.uuid)})
    db.commit()
    db.refresh(conv)
    return conversation_service.detail(db, conv, user)


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: UUID, db: DB, user: CurrentUser):
    with hidden_scope(db, require_tenant(), user):
        return conversation_service.detail(db, conversation_service.readable(db, user, conversation_id), user)


@router.patch("/conversations/{conversation_id}")
def update_conversation(conversation_id: UUID, body: ConversationUpdate, db: DB, user: CurrentUser):
    conv = conversation_service.owned(db, user, conversation_id)
    if body.title is not None:
        title = " ".join(body.title.split())[:120]
        if not title:
            raise HTTPException(status_code=422, detail="Le titre ne peut pas être vide")
        conv.title = title
    if body.pinned is not None:
        conv.pinned = body.pinned
    if body.archived is not None:  # archiver ne supprime rien : les messages restent consultables
        conv.archived_at = (conv.archived_at or utcnow()) if body.archived else None
    if body.shared is not None:
        conv.shared = body.shared
        _audit(db, user, "assistant.conversation_share", {"conversation": str(conv.uuid), "partagee": body.shared})
    db.commit()
    return conversation_service.detail(db, conv, user)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: UUID, db: DB, user: CurrentUser):
    """Supprime la conversation, ses messages et ses liens ; les documents originaux restent intacts."""
    conv = conversation_service.owned(db, user, conversation_id)
    _audit(db, user, "assistant.conversation_delete", {"conversation": str(conv.uuid)})
    db.delete(conv)
    db.commit()


@router.delete("/conversations", status_code=204)
def delete_all_conversations(db: DB, user: CurrentUser):
    """Efface tout l'historique de l'utilisateur courant (droit à l'effacement), jamais celui des autres."""
    convs = (
        db.query(Conversation).filter(Conversation.tenant_id == require_tenant(), Conversation.user_id == user.id).all()
    )
    _audit(db, user, "assistant.history_delete", {"conversations": len(convs)})
    for conv in convs:
        db.delete(conv)
    db.commit()


# ------------------------------------------------------------------ documents associés


@router.post("/conversations/{conversation_id}/documents")
def attach_documents(conversation_id: UUID, body: AttachIn, db: DB, user: CurrentUser):
    conv = conversation_service.owned(db, user, conversation_id)
    with hidden_scope(db, require_tenant(), user):  # un document interdit ne peut pas être joint
        added = conversation_service.attach(db, conv, body.document_ids)
    _audit(db, user, "assistant.document_attach", {"conversation": str(conv.uuid), "documents": added})
    db.commit()
    return conversation_service.detail(db, conv, user)


@router.delete("/conversations/{conversation_id}/documents/{document_id}")
def detach_document(conversation_id: UUID, document_id: UUID, db: DB, user: CurrentUser):
    conv = conversation_service.owned(db, user, conversation_id)
    conversation_service.detach(db, conv, document_id)
    db.commit()
    return conversation_service.detail(db, conv, user)


# ------------------------------------------------------------------ export


@router.get("/conversations/{conversation_id}/export")
def export_conversation(conversation_id: UUID, db: DB, user: CurrentUser, format: Literal["pdf", "md"] = "pdf"):  # noqa: A002 - nom du paramètre public
    conv = conversation_service.readable(db, user, conversation_id)
    with hidden_scope(db, require_tenant(), user):
        view = conversation_service.detail(db, conv, user)
    if view["masked"]:  # l'export reprend les réponses complètes : refusé si l'une d'elles est masquée
        raise HTTPException(
            status_code=403,
            detail="Export indisponible : cette conversation contient des réponses fondées sur des documents "
            "auxquels votre rôle n'a pas accès.",
        )
    documents = view["documents"]
    _audit(db, user, "assistant.conversation_export", {"conversation": str(conv.uuid), "format": format})
    db.commit()
    name = quote(f"conversation_{conv.title[:40]}.{format}")
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{name}"}
    if format == "md":
        return Response(conversation_service.export_markdown(conv, documents), media_type="text/markdown",
                        headers=headers)  # fmt: skip
    return Response(conversation_service.export_pdf(conv, documents), media_type="application/pdf", headers=headers)
