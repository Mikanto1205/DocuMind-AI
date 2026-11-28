"""Documents sensibles et assistant : chaque rôle n'accède qu'à ce que ses droits permettent, y compris par
appel direct des routes, par la recherche de l'assistant et dans les conversations partagées."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.core.tenant_context import tenant_scope
from app.features.anomalies.models import Anomaly
from app.features.assistant import conversations as conv_service
from app.features.assistant import router as assistant_router
from app.features.assistant.models import Conversation, ConversationDocument, ConversationMessage, DocumentChunk
from app.features.bank import router as bank_router
from app.features.documents import access, preview_router
from app.features.documents import router as documents_router
from app.features.documents.models import Document, DocumentLine, ExtractionField
from app.features.exceptions import router as exceptions_router
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "anomalies", "document_lines",
          "assistant_conversations", "assistant_messages", "assistant_conversation_documents", "document_chunks",
          "embedding_configs", "notifications", "notification_states", "notification_preferences", "document_comments")  # fmt: skip
ROLES = {1: "admin", 2: "superviseur", 3: "auditeur", 4: "operateur"}
SECRET = "SECRET-SALAIRE-RAKOTO"
DOCS = {  # id : (type, texte OCR, valeur sensible ou non)
    1: ("facture", "FACTURE FA-1", "FA-2026-001"),
    2: ("cv", "CURRICULUM VITAE\nRakoto", SECRET),
    3: ("releve_bancaire", "RELEVÉ DE COMPTE", SECRET),
    4: ("contrat", "CONTRAT DE TRAVAIL À DURÉE INDÉTERMINÉE\nEntre la société et M. Rakoto", SECRET),
}
SENSITIVE = {2, 3, 4}
PERSON = "Rakoto Jean"  # nom du salarié lu sur le CV (champ RH existant)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    s = sessionmaker(bind=engine)()
    s.add(Tenant(id=1, name="A", slug="a"))
    for i, role in ROLES.items():
        s.add(User(id=i, tenant_id=1, email=f"{role}@x.mg", full_name=role, hashed_password="x", role=role))
    for i, (t, text, value) in DOCS.items():
        s.add(Document(id=i, tenant_id=1, filename=f"d{i}.pdf", stored_path="x", mime_type="image/png",
                       size_bytes=1, sha256=f"{i:064d}", doc_type=t, status="valide", ocr_text=text))  # fmt: skip
        s.add(ExtractionField(tenant_id=1, document_id=i, name="valeur", value=value))
        if i == 2:
            s.add(ExtractionField(tenant_id=1, document_id=i, name="salarie", value=PERSON))
        s.add(DocumentLine(tenant_id=1, document_id=i, line_no=1, description=value))
        s.add(Anomaly(tenant_id=1, document_id=i, kind="incoherence", message=f"écart {value}"))
        s.add(DocumentChunk(tenant_id=1, document_id=i, model="m", chunk_index=0, text=value, dimension=1,
                            digest="d", vector=[0.0]))  # fmt: skip
    s.commit()
    yield s
    s.close()


def user(db, role):
    return db.get(User, next(i for i, r in ROLES.items() if r == role))


def uuid_of(db, doc_id):
    return db.get(Document, doc_id).uuid


# --- Règle d'accès -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("role,expected", [("admin", set()), ("superviseur", set()), ("auditeur", SENSITIVE),
                                          ("operateur", SENSITIVE)])  # fmt: skip
def test_hidden_documents_by_role(db, role, expected):
    assert access.hidden_ids(db, 1, user(db, role)) == expected


# --- Appels directs des routes documentaires ---------------------------------------------------------------------

DIRECT = {
    "détail": lambda db, uid, u: documents_router.get_document(uid, db, u),
    "fichier": lambda db, uid, u: documents_router.get_file(uid, db, u),
    "json": lambda db, uid, u: documents_router.get_json(uid, db, u),
    "lignes": lambda db, uid, u: documents_router.get_lines(uid, db, u),
    "pages": lambda db, uid, u: preview_router.page_count(uid, db, u),
    "aperçu": lambda db, uid, u: preview_router.preview(uid, 1, db, u),
    "liens": lambda db, uid, u: exceptions_router.links(uid, db, u),
    "rapprochement": lambda db, uid, u: bank_router.matching(uid, db, u),
}


@pytest.mark.parametrize("route", list(DIRECT))
@pytest.mark.parametrize("role", ["auditeur", "operateur"])
@pytest.mark.parametrize("doc_id", sorted(SENSITIVE), ids=["cv", "releve_bancaire", "contrat_de_travail"])
def test_direct_api_calls_to_sensitive_documents_are_refused(db, route, role, doc_id):
    with tenant_scope(1), pytest.raises(HTTPException) as e:
        DIRECT[route](db, uuid_of(db, doc_id), user(db, role))
    assert e.value.status_code == 404 and e.value.detail == "Document introuvable"  # aucun indice d'existence


@pytest.mark.parametrize("role", ["admin", "superviseur"])
def test_authorised_roles_open_sensitive_documents(db, role):
    with tenant_scope(1):
        assert documents_router.get_document(uuid_of(db, 2), db, user(db, role)).id == 2
        assert documents_router.get_json(uuid_of(db, 3), db, user(db, role))["type"] == "releve_bancaire"


@pytest.mark.parametrize("role", list(ROLES.values()))
def test_ordinary_documents_stay_open_to_every_role(db, role):
    with tenant_scope(1):
        assert documents_router.get_document(uuid_of(db, 1), db, user(db, role)).id == 1


@pytest.mark.parametrize("role", ["operateur", "superviseur"])
def test_writes_on_a_sensitive_document_follow_the_same_rule(db, role):
    from app.features.documents.schemas import RejectIn

    with tenant_scope(1):
        if role == "operateur":
            with pytest.raises(HTTPException) as e:
                documents_router.reject(uuid_of(db, 2), RejectIn(reason="test"), db, user(db, role))
            assert e.value.status_code == 404
        else:
            assert documents_router._get(db, uuid_of(db, 2), user(db, role)).id == 2


def list_ids(db, u):
    params = dict(search=None, status=None, doc_type=None, supplier=None, min_amount=None, max_amount=None,  # noqa: C408
                  date_from=None, date_to=None, has_anomalies=None, escalated=None, min_fraud_score=None,
                  limit=100, skip=0)  # fmt: skip
    with tenant_scope(1):
        return {d.id for d in documents_router.list_documents(**params, db=db, user=u)}


@pytest.mark.parametrize("role,visible", [("admin", {1, 2, 3, 4}), ("superviseur", {1, 2, 3, 4}), ("auditeur", {1}),
                                          ("operateur", {1})])  # fmt: skip
def test_document_list_by_role(db, role, visible):
    assert list_ids(db, user(db, role)) == visible


# --- Recherche documentaire de l'assistant -----------------------------------------------------------------------


@pytest.mark.parametrize("role", ["auditeur", "operateur"])
def test_assistant_scope_hides_sensitive_content_from_every_query(db, role):
    with access.hidden_scope(db, 1, user(db, role)):
        assert {d.id for d in db.query(Document)} == {1}
        for model in (ExtractionField, DocumentLine, Anomaly, DocumentChunk):  # sources du contexte et des calculs
            assert {r.document_id for r in db.query(model)} == {1}
        assert db.query(ExtractionField).filter(ExtractionField.value.contains("SECRET")).count() == 0
        assert db.query(DocumentChunk).filter(DocumentChunk.text.contains("SECRET")).count() == 0
        assert db.get(Document, 2) is None or db.query(Document).filter(Document.id == 2).first() is None
    assert db.query(Document).count() == 4  # hors périmètre : aucun effet


def test_assistant_scope_has_no_effect_for_authorised_roles(db):
    with access.hidden_scope(db, 1, user(db, "superviseur")):
        assert db.query(DocumentChunk).filter(DocumentChunk.text.contains("SECRET")).count() == 3


def test_sensitive_document_cannot_be_attached_to_a_conversation(db):
    op, cv, invoice = user(db, "operateur"), uuid_of(db, 2), uuid_of(db, 1)
    with tenant_scope(1):
        conv = conv_service.create(db, op, "Questions")
        with access.hidden_scope(db, 1, op), pytest.raises(HTTPException) as e:
            conv_service.attach(db, conv, [cv, invoice])  # appel direct avec l'identifiant du CV
        assert e.value.status_code == 404 and e.value.detail == "Document introuvable"
        with access.hidden_scope(db, 1, op):
            assert conv_service.attach(db, conv, [invoice]) == 1  # document ordinaire : accepté
    assert {link.document_id for link in db.query(ConversationDocument)} == {1}


# --- Conversations partagées : aucune fuite de contenu -----------------------------------------------------------


@pytest.fixture
def shared(db):
    sup = user(db, "superviseur")
    conv = Conversation(tenant_id=1, user_id=sup.id, title="Salaire de M. Rakoto ?", shared=True)
    db.add(conv)
    db.flush()
    db.add(ConversationMessage(tenant_id=1, conversation_id=conv.id, role="user", text="Salaire de M. Rakoto ?"))
    db.add(ConversationMessage(tenant_id=1, conversation_id=conv.id, role="ai", text=f"Son salaire : {SECRET}.",
                               data={"sources": [{"id": str(uuid_of(db, 2)), "filename": "d2.pdf"}]}))  # fmt: skip
    db.add(ConversationMessage(tenant_id=1, conversation_id=conv.id, role="user", text="Facture FA-2026-001 réglée ?"))
    db.add(ConversationMessage(tenant_id=1, conversation_id=conv.id, role="ai", text="Facture FA-2026-001 réglée.",
                               data={"sources": [{"id": str(uuid_of(db, 1)), "filename": "d1.pdf"}]}))  # fmt: skip
    db.add(ConversationDocument(tenant_id=1, conversation_id=conv.id, document_id=2, origin="source"))
    db.commit()
    return conv


@pytest.mark.parametrize("role", ["auditeur", "operateur"])
def test_shared_conversation_masks_answers_based_on_forbidden_documents(db, shared, role):
    u = user(db, role)
    with tenant_scope(1):
        view = assistant_router.get_conversation(shared.uuid, db, u)
    texts = [m["text"] for m in view["messages"]]
    assert SECRET not in repr(view) and str(uuid_of(db, 2)) not in repr(view)
    assert texts[0] == conv_service.QUESTION_MASKED and texts[1] == conv_service.MASKED
    assert texts[2:] == ["Facture FA-2026-001 réglée ?", "Facture FA-2026-001 réglée."]  # échange normal intact
    assert view["masked"] == 2 and view["documents"] == [] and view["title"] == conv_service.TITLE_MASKED
    assert "Rakoto" not in repr(view)


def test_shared_conversation_is_complete_for_authorised_roles(db, shared):
    with tenant_scope(1):
        view = assistant_router.get_conversation(shared.uuid, db, user(db, "admin"))
    assert SECRET in view["messages"][1]["text"] and view["masked"] == 0
    assert db.query(ConversationMessage).filter(ConversationMessage.text.contains(SECRET)).count() == 1  # intact


def test_shared_conversation_export_is_refused_when_an_answer_is_masked(db, shared, monkeypatch):
    monkeypatch.setattr(assistant_router, "log_action", lambda *a, **k: None)
    with tenant_scope(1), pytest.raises(HTTPException) as e:
        assistant_router.export_conversation(shared.uuid, db, user(db, "auditeur"), format="md")
    assert e.value.status_code == 403 and SECRET not in str(e.value.detail)


def test_list_preview_is_masked_for_an_answer_citing_a_forbidden_document(db, shared):
    """Conversation de l'opérateur antérieure à la correction : l'aperçu de la liste ne reprend pas la réponse."""
    shared.user_id = user(db, "operateur").id
    db.query(ConversationMessage).filter(ConversationMessage.text.startswith("Facture")).delete()  # dernier = masqué
    db.commit()
    with tenant_scope(1):
        listing = assistant_router.list_conversations(db, user(db, "operateur"), search=None, status="toutes",
                                                      days=None, start_date=None, end_date=None, page=1, size=20)  # fmt: skip
    assert SECRET not in repr(listing) and listing["items"][0]["preview"] == conv_service.MASKED


def test_masking_never_changes_stored_messages(db, shared):
    with tenant_scope(1):
        assistant_router.get_conversation(shared.uuid, db, user(db, "operateur"))
    db.commit()
    stored = db.query(ConversationMessage).filter(ConversationMessage.role == "ai").order_by(ConversationMessage.id)
    assert SECRET in stored.first().text


def test_roles_used_are_the_existing_ones():
    from app.features.hr.service import SEE_PEOPLE

    assert all(access.can_see_sensitive(SimpleNamespace(role=r)) == (r in SEE_PEOPLE) for r in ROLES.values())


# --- Informations visibles dans l'interface : types, exceptions, anomalies, notifications ------------------------


def test_document_types_hide_sensitive_counts(db):
    with tenant_scope(1):
        auditor = documents_router.document_types(db, user(db, "auditeur"))
        admin = documents_router.document_types(db, user(db, "admin"))
    assert [(t["type"], t["count"]) for t in auditor] == [("facture", 1)]
    assert {t["type"] for t in admin} == {"facture", "cv", "releve_bancaire", "contrat"}


@pytest.mark.parametrize("role,visible", [("auditeur", {"d1.pdf"}), ("operateur", {"d1.pdf"}),
                                          ("superviseur", {f"d{i}.pdf" for i in DOCS})])  # fmt: skip
def test_exception_list_and_summary_by_role(db, role, visible):
    db.query(Document).update({Document.status: "erreur"})
    db.commit()
    with tenant_scope(1):
        items = exceptions_router.list_exceptions(db, user(db, role))
        total = exceptions_router.summary(db, user(db, role))["total"]
    assert {i["filename"] for i in items} == visible and total == len(visible)


@pytest.mark.parametrize("role,visible", [("auditeur", {1}), ("operateur", {1}), ("admin", set(DOCS))])
def test_anomaly_list_and_summary_by_role(db, role, visible):
    from app.features.anomalies import router as anomalies_router

    with tenant_scope(1):
        items = anomalies_router.list_anomalies(None, db, user(db, role))
        total = anomalies_router.summary(db, user(db, role))["total"]
    assert {a.document_id for a in items} == visible and total == len(visible)
    assert role == "admin" or all(SECRET not in a.message for a in items)


@pytest.fixture
def notes(db):
    from app.features.notifications.models import Notification

    rows = {
        "cv": Notification(tenant_id=1, document_id=2, kind="alerte", category="documents", priority="moyenne",
                           title="Échec du traitement d'un document", message="« d2.pdf » n'a pas pu être lu"),
        "facture": Notification(tenant_id=1, document_id=1, kind="alerte", category="documents", priority="moyenne",
                                title="Échec du traitement d'un document", message="« d1.pdf » n'a pas pu être lu"),
        "general": Notification(tenant_id=1, kind="alerte", category="documents", priority="elevee",
                                title="Anomalies documentaires à traiter", message="2 anomalie(s)"),
    }  # fmt: skip
    db.add_all(rows.values())
    db.commit()
    return rows


@pytest.mark.parametrize("role", ["auditeur", "operateur"])
def test_notifications_of_a_sensitive_document_are_invisible(db, notes, role):
    from app.features.notifications import router as notifications_router
    from app.features.notifications import service as notifications

    u = user(db, role)
    listing = notifications.listing(db, u, 1)
    assert {i["message"] for i in listing["items"]} == {notes["facture"].message, notes["general"].message}
    assert "d2.pdf" not in repr(listing) and listing["total"] == 2 and notifications.unread(db, u, 1) == 2
    with tenant_scope(1), pytest.raises(HTTPException) as e:  # appel direct avec l'identifiant de la notification
        notifications_router.mark_read(notes["cv"].uuid, db, u)
    assert e.value.status_code == 404


def test_notifications_stay_complete_for_authorised_roles(db, notes):
    from app.features.notifications import service as notifications

    assert notifications.listing(db, user(db, "superviseur"), 1)["total"] == 3


# --- Conversations partagées : questions, titres, anciennes réponses sans source ---------------------------------


def add_messages(db, conv, *messages):
    for role, text, data in messages:
        db.add(ConversationMessage(tenant_id=1, conversation_id=conv.id, role=role, text=text, data=data))
    db.commit()


def view_of(db, conv, role):
    with tenant_scope(1):
        return assistant_router.get_conversation(conv.uuid, db, user(db, role))


def test_question_naming_the_person_is_masked_even_without_masked_answer(db, shared):
    add_messages(db, shared, ("user", f"Quel est le poste de {PERSON.upper()} ?", None),
                 ("ai", "Je n'ai trouvé aucun document correspondant.", {"sources": []}))  # fmt: skip
    texts = [m["text"] for m in view_of(db, shared, "auditeur")["messages"]]
    assert texts[4] == conv_service.QUESTION_MASKED and texts[5] == "Je n'ai trouvé aucun document correspondant."


def test_old_answers_without_sources_are_masked_only_when_they_name_a_hidden_document(db, shared):
    add_messages(db, shared, ("user", "Et le dossier ?", None), ("ai", f"Le dossier concerne {PERSON}.", None),
                 ("user", "Combien de factures ?", None), ("ai", "Il y a 1 facture.", None))  # fmt: skip
    texts = [m["text"] for m in view_of(db, shared, "operateur")["messages"]]
    assert texts[4:] == [
        conv_service.QUESTION_MASKED,
        conv_service.MASKED,
        "Combien de factures ?",
        "Il y a 1 facture.",
    ]


def test_author_keeps_seeing_their_own_questions(db, shared):
    shared.user_id = user(db, "operateur").id
    db.commit()
    view = view_of(db, shared, "operateur")
    assert view["messages"][0]["text"] == "Salaire de M. Rakoto ?" and view["title"] == "Salaire de M. Rakoto ?"
    assert view["messages"][1]["text"] == conv_service.MASKED  # le contenu du document reste masqué


def test_authorised_roles_see_questions_and_titles(db, shared):
    add_messages(db, shared, ("user", f"Poste de {PERSON} ?", None))
    view = view_of(db, shared, "superviseur")
    assert view["masked"] == 0 and view["title"] == "Salaire de M. Rakoto ?" and PERSON in repr(view)


def test_short_or_numeric_marks_never_mask_ordinary_messages(db):
    with tenant_scope(1):
        _, marks = access.hidden_marks(db, 1, user(db, "auditeur"))
    assert "d2" not in marks and "d2.pdf" in marks and PERSON.casefold() in marks
    assert not access.mentions("Combien de factures d2 ?", marks)
