"""Gestion des conversations de l'assistant : historique, épinglage, archivage, partage, documents, export.

Droits : une conversation appartient à un utilisateur et à son tenant. Seul son auteur la modifie ; partagée,
elle est lisible (lecture seule) par les membres du même tenant. Tout autre accès répond 404.
Le contenu (questions, réponses) n'est conservé qu'ici, effaçable ; le journal d'audit inaltérable n'en reçoit
que des métadonnées (longueur, identifiants), jamais le texte.
"""

import datetime as dt
import html
import io
import re
from uuid import UUID

import pymupdf
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from app.core.orm import utcnow
from app.core.tenant_context import require_tenant
from app.features.assistant.models import Conversation, ConversationDocument, ConversationMessage
from app.features.documents.models import Document
from app.features.users.models import User

TITLE_LEN = 80
HISTORY = 4  # derniers messages transmis comme contexte d'une question de suivi (limite de contexte)
PREVIEW_LEN = 140
MAX_PAGE_SIZE = 50
MAX_ATTACHED = 10  # documents joints au plus par conversation
STATUSES = ("toutes", "recentes", "epinglees", "archivees", "partagees")
RECENT_DAYS = 7


def title_from(question: str) -> str:
    """Titre lisible tiré de la première question (une ligne, coupé au mot)."""
    text = " ".join(question.split())
    if len(text) <= TITLE_LEN:
        return text
    cut = text[:TITLE_LEN].rsplit(" ", 1)[0]
    return f"{cut}…"


# ------------------------------------------------------------------ accès


def _query(db: Session):
    return db.query(Conversation).filter(Conversation.tenant_id == require_tenant())


def owned(db: Session, user: User, uid: UUID) -> Conversation:
    """Conversation modifiable : celle de l'utilisateur courant uniquement ; 404 sinon (même collègue)."""
    conv = _query(db).filter(Conversation.uuid == uid, Conversation.user_id == user.id).first()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return conv


def readable(db: Session, user: User, uid: UUID) -> Conversation:
    """Conversation lisible : la sienne, ou une conversation partagée du même tenant ; 404 sinon."""
    conv = (
        _query(db)
        .filter(Conversation.uuid == uid, or_(Conversation.user_id == user.id, Conversation.shared.is_(True)))
        .first()
    )
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation introuvable")
    return conv


def create(db: Session, user: User, title: str | None = None) -> Conversation:
    conv = Conversation(tenant_id=require_tenant(), user_id=user.id, title=title_from(title or "Nouvelle conversation"))
    db.add(conv)
    db.flush()
    return conv


# ------------------------------------------------------------------ liste


def list_for(
    db: Session,
    user: User,
    *,
    search: str | None = None,
    status: str = "toutes",
    since: dt.datetime | None = None,
    until: dt.datetime | None = None,
    page: int = 1,
    size: int = 20,
) -> dict:
    """Conversations de l'utilisateur, filtrées et paginées ; épinglées d'abord, puis par dernière activité.
    « toutes » et « récentes » excluent les archivées ; « archivées » ne montre qu'elles."""
    tid = require_tenant()
    if status not in STATUSES:
        raise ValueError("Filtre inconnu")
    q = _query(db).filter(Conversation.user_id == user.id)
    if status == "archivees":
        q = q.filter(Conversation.archived_at.isnot(None))
    else:
        q = q.filter(Conversation.archived_at.is_(None))
    if status == "epinglees":
        q = q.filter(Conversation.pinned.is_(True))
    if status == "partagees":
        q = q.filter(Conversation.shared.is_(True))
    if status == "recentes":
        q = q.filter(Conversation.updated_at >= utcnow() - dt.timedelta(days=RECENT_DAYS))
    if since:
        q = q.filter(Conversation.updated_at >= since)
    if until:
        q = q.filter(Conversation.updated_at < until)
    if search and search.strip():
        like = f"%{search.strip()}%"
        in_messages = db.query(ConversationMessage.conversation_id).filter(
            ConversationMessage.tenant_id == tid, ConversationMessage.text.ilike(like)
        )
        q = q.filter(or_(Conversation.title.ilike(like), Conversation.id.in_(in_messages)))

    total = q.count()
    size = max(1, min(size, MAX_PAGE_SIZE))
    convs = (
        q.order_by(Conversation.pinned.desc(), Conversation.updated_at.desc())
        .offset((max(page, 1) - 1) * size)
        .limit(size)
        .all()
    )
    ids = [c.id for c in convs]
    counts = dict(
        db.query(ConversationMessage.conversation_id, func.count(ConversationMessage.id))
        .filter(ConversationMessage.tenant_id == tid, ConversationMessage.conversation_id.in_(ids))
        .group_by(ConversationMessage.conversation_id)
        .all()
    ) if ids else {}  # fmt: skip
    docs = dict(
        db.query(ConversationDocument.conversation_id, func.count(ConversationDocument.document_id))
        .filter(ConversationDocument.tenant_id == tid, ConversationDocument.conversation_id.in_(ids))
        .group_by(ConversationDocument.conversation_id)
        .all()
    ) if ids else {}  # fmt: skip
    from app.features.documents.access import hidden_marks

    hidden, marks = hidden_marks(db, tid, user)
    # Aperçu : dernier message de chaque conversation (une requête)
    last_ids = (
        db.query(func.max(ConversationMessage.id))
        .filter(ConversationMessage.tenant_id == tid, ConversationMessage.conversation_id.in_(ids))
        .group_by(ConversationMessage.conversation_id)
    )
    last = {
        m.conversation_id: m
        for m in db.query(ConversationMessage).filter(ConversationMessage.id.in_(last_ids)).all()
    } if ids else {}  # fmt: skip
    return {
        "total": total,
        "page": max(page, 1),
        "size": size,
        "items": [
            summary(
                c,
                counts.get(c.id, 0),
                docs.get(c.id, 0),
                last.get(c.id),
                masked=bool(last.get(c.id)) and is_masked(last[c.id], hidden, marks),
            )
            for c in convs
        ],
    }


MASKED = (
    "Réponse masquée : elle s'appuie sur des documents auxquels votre rôle n'a pas accès "
    "(données personnelles ou financières sensibles)."
)


QUESTION_MASKED = "Question masquée : elle porte sur des documents auxquels votre rôle n'a pas accès."
TITLE_MASKED = "Conversation (titre masqué)"


def is_masked(m: ConversationMessage, hidden: set[str], marks: frozenset[str] = frozenset()) -> bool:
    """Réponse qui cite un document que le lecteur ne peut pas voir (jamais modifiée en base : masquée à la lecture).
    Réponse sans source enregistrée (ancienne réponse) : masquée seulement si elle nomme un document masqué."""
    if not hidden or m.role != "ai":
        return False
    sources = (m.data or {}).get("sources") or []
    if sources:
        return any(s.get("id") in hidden for s in sources)
    from app.features.documents.access import mentions

    return mentions(m.text, marks)


def masked_flags(messages: list[ConversationMessage], hidden: set[str], marks: frozenset[str], author: bool) -> list:
    """Messages à masquer pour ce lecteur. Une question l'est si sa réponse est masquée ou si elle nomme un
    document masqué, sauf pour son auteur (il connaît sa propre question). Les autres restent visibles."""
    from app.features.documents.access import mentions

    flags = [is_masked(m, hidden, marks) for m in messages]
    if hidden and not author:
        for i, m in enumerate(messages):
            if m.role == "user":
                answered = i + 1 < len(messages) and messages[i + 1].role == "ai" and flags[i + 1]
                flags[i] = answered or mentions(m.text, marks)
    return flags


def _preview(m: ConversationMessage | None) -> str | None:
    if m is None:
        return None
    # Marques Markdown retirées (titres, gras, tableaux, puces) ; les renvois [#1] aux sources sont gardés
    text = re.sub(r"(?m)^\s*(#+|[-*•]|\d+[.)]|>)\s+", "", m.text)
    text = " ".join(re.sub(r"\*\*|`|\|[\s:|-]*\||\|", " ", text).split())
    return text if len(text) <= PREVIEW_LEN else text[:PREVIEW_LEN].rsplit(" ", 1)[0] + "…"


def summary(
    c: Conversation, messages: int, documents: int, last: ConversationMessage | None = None, masked: bool = False
) -> dict:
    return {
        "id": c.uuid,
        "title": c.title,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
        "messages": messages,
        "documents": documents,
        "pinned": c.pinned,
        "archived": c.archived_at is not None,
        "shared": c.shared,
        "preview": MASKED if masked else _preview(last),
        "last_role": last.role if last else None,
    }


def counters(db: Session, user: User) -> dict:
    """Effectifs par filtre, pour les onglets."""
    base = _query(db).filter(Conversation.user_id == user.id)
    active = base.filter(Conversation.archived_at.is_(None))
    return {
        "toutes": active.count(),
        "recentes": active.filter(Conversation.updated_at >= utcnow() - dt.timedelta(days=RECENT_DAYS)).count(),
        "epinglees": active.filter(Conversation.pinned.is_(True)).count(),
        "archivees": base.filter(Conversation.archived_at.isnot(None)).count(),
        "partagees": active.filter(Conversation.shared.is_(True)).count(),
    }


# ------------------------------------------------------------------ détail


def _document(link: ConversationDocument) -> dict:
    d = link.document
    return {
        "id": d.uuid,
        "filename": d.filename,
        "mime_type": d.mime_type,
        "size_bytes": d.size_bytes,
        "doc_type": d.doc_type,
        "doc_type_label": d.doc_type_label,
        "status": d.status,
        "created_at": d.created_at,
        "origin": link.origin,
        "added_at": link.added_at,
    }


def detail(db: Session, conv: Conversation, user: User) -> dict:
    """Messages (ordre chronologique), documents associés, état. Une source dont le document a été supprimé
    depuis n'est plus proposée (le lien a disparu avec lui)."""
    links = (
        db.query(ConversationDocument)
        .options(selectinload(ConversationDocument.document))
        .filter(ConversationDocument.conversation_id == conv.id, ConversationDocument.tenant_id == conv.tenant_id)
        .order_by(ConversationDocument.added_at)
        .all()
    )
    from app.features.documents.access import hidden_marks, mentions

    hidden, marks = hidden_marks(db, conv.tenant_id, user)
    alive = {str(link.document.uuid) for link in links if link.document is not None}
    cited = {s["id"] for m in conv.messages for s in ((m.data or {}).get("sources") or [])}
    if cited - alive:  # source citée avant l'ajout des liens, ou document d'un message plus ancien
        uuids = [UUID(s) for s in cited - alive if re.fullmatch(r"[0-9a-f-]{36}", s)]
        alive |= {
            str(u)
            for (u,) in db.query(Document.uuid).filter(Document.tenant_id == conv.tenant_id, Document.uuid.in_(uuids))
        }
    author = conv.user_id == user.id
    flags = masked_flags(list(conv.messages), hidden, marks, author)
    messages, masked = [], 0
    for m, hide in zip(conv.messages, flags, strict=True):
        if hide:  # partagée par un rôle autorisé : le contenu ne sort pas pour ce lecteur
            masked += 1
            text = MASKED if m.role == "ai" else QUESTION_MASKED
            messages.append({"role": m.role, "text": text, "data": None, "created_at": m.created_at})
            continue
        data = dict(m.data) if m.data else None
        if data and data.get("sources"):
            data["sources"] = [s for s in data["sources"] if s["id"] in alive]
        messages.append({"role": m.role, "text": m.text, "data": data, "created_at": m.created_at})
    head = summary(conv, len(conv.messages), len(links))
    first = next((i for i, m in enumerate(conv.messages) if m.role == "user"), None)
    if not author and (mentions(conv.title, marks) or (first is not None and flags[first])):
        head["title"] = TITLE_MASKED  # le titre reprend la première question
    return {
        **head,
        "owner": author,
        "masked": masked,
        "messages": messages,
        "documents": [_document(link) for link in links if link.document is not None],
    }


# ------------------------------------------------------------------ documents associés


def link_documents(db: Session, conv: Conversation, documents: list[Document], origin: str) -> int:
    """Associe des documents (du même tenant) ; un document déjà joint reste joint même s'il est aussi cité."""
    existing = {
        link.document_id: link
        for link in db.query(ConversationDocument).filter(ConversationDocument.conversation_id == conv.id)
    }
    added = 0
    for d in documents:
        if d.tenant_id != conv.tenant_id:
            continue
        link = existing.get(d.id)
        if link is None:
            db.add(ConversationDocument(conversation_id=conv.id, document_id=d.id, tenant_id=conv.tenant_id,
                                        origin=origin))  # fmt: skip
            added += 1
        elif origin == "joint" and link.origin != "joint":
            link.origin = "joint"
    return added


def attach(db: Session, conv: Conversation, uids: list[UUID]) -> int:
    """Joint des documents désignés par leur identifiant public ; tous doivent exister dans le tenant."""
    docs = db.query(Document).filter(Document.tenant_id == conv.tenant_id, Document.uuid.in_(uids)).all()
    if len(docs) != len(set(uids)):
        raise HTTPException(status_code=404, detail="Document introuvable")
    joined = (
        db.query(func.count())
        .select_from(ConversationDocument)
        .filter(ConversationDocument.conversation_id == conv.id, ConversationDocument.origin == "joint")
        .scalar()
    )
    if joined + len(docs) > MAX_ATTACHED:
        raise HTTPException(status_code=422, detail=f"{MAX_ATTACHED} documents joints au maximum par conversation")
    return link_documents(db, conv, docs, "joint")


def detach(db: Session, conv: Conversation, uid: UUID) -> None:
    """Retire le lien uniquement : le document original n'est jamais touché."""
    link = (
        db.query(ConversationDocument)
        .join(Document, Document.id == ConversationDocument.document_id)
        .filter(ConversationDocument.conversation_id == conv.id, Document.uuid == uid)
        .first()
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Document non associé à cette conversation")
    db.delete(link)


def attached_ids(db: Session, conv: Conversation | None) -> list[int]:
    """Documents joints par l'utilisateur : favorisés par la recherche, sans être envoyés systématiquement."""
    if conv is None:
        return []
    return [
        i
        for (i,) in db.query(ConversationDocument.document_id).filter(
            ConversationDocument.conversation_id == conv.id, ConversationDocument.origin == "joint"
        )
    ]


# ------------------------------------------------------------------ échanges


def history(conv: Conversation | None, upto: int | None = None) -> tuple[list[dict], str | None]:
    """Contexte d'une question de suivi : les derniers échanges, et la question précédente (pour la recherche).
    `upto` : ne considérer que les messages d'avant cet index (régénération d'une réponse).

    Seules les réponses rédigées par l'IA sont renvoyées à l'IA : elles ne contiennent que des informations déjà
    autorisées à sortir. Une réponse « recherche seule » peut citer des documents gardés en local (CV…) : exclue.
    """
    if conv is None:
        return [], None
    messages = conv.messages[:upto] if upto is not None else conv.messages
    recent = messages[-HISTORY:]
    turns = [
        {"role": m.role, "text": m.text[:600]}
        for m in recent
        if m.role == "user" or ("groq" in ((m.data or {}).get("engine") or ""))
    ]
    previous = next((m.text for m in reversed(messages) if m.role == "user"), None)
    return turns, previous


DATA_KEYS = ("facts", "sources", "engine", "intent", "method", "blocks", "notices", "explain")


def _data(result: dict) -> dict:
    """Données affichées avec la réponse (relecture de l'historique) : sources, blocs, remarques, explication."""
    return {k: result.get(k) for k in DATA_KEYS if result.get(k) is not None}


def recent_ids(db: Session, conv: Conversation | None, upto: int | None = None) -> list[int]:
    """Documents cités par la dernière réponse : « sa date d'échéance ? » porte sur eux."""
    if conv is None:
        return []
    messages = conv.messages[:upto] if upto is not None else conv.messages
    last = next((m for m in reversed(messages) if m.role == "ai"), None)
    uids = [UUID(s["id"]) for s in ((last.data or {}).get("sources") or [])[:5]] if last else []
    if not uids:
        return []
    found = dict(
        db.query(Document.uuid, Document.id).filter(Document.tenant_id == conv.tenant_id, Document.uuid.in_(uids))
    )
    return [found[u] for u in uids if u in found]


def _link_sources(db: Session, conv: Conversation, result: dict) -> None:
    uids = [UUID(s["id"]) for s in result.get("sources") or []]
    if uids:
        docs = db.query(Document).filter(Document.tenant_id == conv.tenant_id, Document.uuid.in_(uids)).all()
        link_documents(db, conv, docs, "cite")


def record(db: Session, user: User, conv: Conversation | None, question: str, result: dict) -> Conversation:
    """Enregistre la question et la réponse, associe les documents cités ; crée la conversation au besoin.
    Une conversation sans titre propre (« Nouvelle conversation ») prend celui de sa première question."""
    tid = require_tenant()
    if conv is None:
        conv = create(db, user, question)
    elif not conv.messages and conv.title == "Nouvelle conversation":
        conv.title = title_from(question)
    db.add(ConversationMessage(tenant_id=tid, conversation_id=conv.id, role="user", text=question))
    db.add(ConversationMessage(tenant_id=tid, conversation_id=conv.id, role="ai", text=result["answer"],
                               data=_data(result)))  # fmt: skip
    _link_sources(db, conv, result)
    conv.updated_at = utcnow()
    if conv.archived_at is not None:  # reprendre une conversation archivée la ramène dans l'historique actif
        conv.archived_at = None
    return conv


def last_exchange(conv: Conversation) -> tuple[int, ConversationMessage, ConversationMessage]:
    """Dernière question et sa réponse, pour une régénération ; 409 si la conversation ne finit pas ainsi."""
    msgs = conv.messages
    if len(msgs) < 2 or msgs[-1].role != "ai" or msgs[-2].role != "user":
        raise HTTPException(status_code=409, detail="Aucune réponse à régénérer")
    return len(msgs) - 2, msgs[-2], msgs[-1]


def replace_answer(db: Session, conv: Conversation, message: ConversationMessage, result: dict) -> None:
    message.text = result["answer"]
    message.data = _data(result)
    message.created_at = utcnow()
    _link_sources(db, conv, result)
    conv.updated_at = utcnow()


# ------------------------------------------------------------------ export


def _when(value: dt.datetime) -> str:
    return value.astimezone().strftime("%d/%m/%Y %H:%M")


def export_markdown(conv: Conversation, documents: list[dict]) -> str:
    lines = [f"# {conv.title}", "", f"Dernière activité : {_when(conv.updated_at)}", ""]
    if documents:
        lines += ["## Documents associés", ""] + [f"- {d['filename']}" for d in documents] + [""]
    lines += ["## Échanges", ""]
    for m in conv.messages:
        who = "Vous" if m.role == "user" else "Assistant DocuMind AI"
        lines += [f"**{who}** — {_when(m.created_at)}", "", m.text, ""]
    return "\n".join(lines)


def _inline(text: str) -> str:
    """Texte échappé, gras **…** conservé : aucun HTML venant d'un message n'est interprété."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text))


def _message_html(text: str) -> str:
    """Rendu simple du Markdown d'une réponse : paragraphes, listes, tableaux (mêmes règles que l'écran)."""
    out, lines, i = [], text.splitlines(), 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|?[\s:|-]+\|?", lines[i + 1].strip()):
            rows = [line]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            head = "".join(f"<th>{_inline(c)}</th>" for c in cells[0])
            body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in cells[1:])
            out.append(f"<table><tr>{head}</tr>{body}</table>")
            continue
        if re.match(r"^([-*•]|\d+[.)])\s+", line):
            ordered = bool(re.match(r"^\d", line))
            items = []
            while i < len(lines) and re.match(r"^([-*•]|\d+[.)])\s+", lines[i].strip()):
                items.append(re.sub(r"^([-*•]|\d+[.)])\s+", "", lines[i].strip()))
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        if line:
            out.append(f"<p>{_inline(line)}</p>")
        i += 1
    return "".join(out)


PDF_CSS = """
body { font-family: sans-serif; font-size: 10pt; color: #1e293b; }
h1 { font-size: 16pt; color: #0f172a; margin-bottom: 2pt; }
h2 { font-size: 11pt; color: #1d4ed8; margin-top: 10pt; }
.meta { color: #64748b; font-size: 9pt; }
.who { font-weight: bold; margin-top: 8pt; }
.user { color: #1d4ed8; }
.ai { color: #047857; }
table { border-collapse: collapse; margin: 4pt 0; }
th, td { border: 1px solid #cbd5e1; padding: 2pt 4pt; font-size: 9pt; }
th { background: #f1f5f9; }
"""


def export_pdf(conv: Conversation, documents: list[dict]) -> bytes:
    """PDF de la conversation, généré côté serveur (PyMuPDF), paginé automatiquement."""
    meta = f"Dernière activité : {_when(conv.updated_at)} · {len(conv.messages)} message(s)"
    parts = [f"<h1>{html.escape(conv.title)}</h1>", f"<p class='meta'>{meta}</p>"]
    if documents:
        parts.append("<h2>Documents associés</h2><ul>")
        parts += [f"<li>{html.escape(d['filename'])}</li>" for d in documents]
        parts.append("</ul>")
    parts.append("<h2>Échanges</h2>")
    for m in conv.messages:
        cls, who = ("user", "Vous") if m.role == "user" else ("ai", "Assistant DocuMind AI")
        parts.append(f"<p class='who {cls}'>{who} <span class='meta'>· {_when(m.created_at)}</span></p>")
        parts.append(_message_html(m.text))
    story = pymupdf.Story(html="".join(parts), user_css=PDF_CSS)
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    rect = pymupdf.paper_rect("a4")
    area = rect + (40, 50, -40, -50)
    more = True
    while more:
        device = writer.begin_page(rect)
        more, _ = story.place(area)
        story.draw(device)
        writer.end_page()
    writer.close()
    return buffer.getvalue()
