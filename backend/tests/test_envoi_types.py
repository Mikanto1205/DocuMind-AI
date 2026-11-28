"""Types de documents autorisés par intégration : contrôlés avant tout envoi, manuel ou automatique."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.features.documents.models import Document, ExtractionField
from app.features.integrations import delivery, export
from app.features.integrations.models import ErpTemplate, Integration, IntegrationDelivery
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "erp_templates", "integrations",
          "integration_deliveries", "validation_events")  # fmt: skip
DOCS = {1: "facture", 2: "cv", 3: "releve_bancaire"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    make_session = sessionmaker(bind=engine)
    with make_session() as s:
        s.add(Tenant(id=1, name="A", slug="a"))
        s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
        s.add(Integration(id=1, tenant_id=1, name="ERP", kind="erp", url="https://erp.example.test/in",
                          enabled=True, auto_send=True, doc_types=["facture"],
                          mapping_rows=[{"target": "nom", "source": "nom", "type": "texte"}]))  # fmt: skip
        for i, t in DOCS.items():
            s.add(Document(id=i, tenant_id=1, filename=f"{t}.pdf", stored_path="x", mime_type="application/pdf",
                           size_bytes=1, sha256=f"{i:064d}", doc_type=t, status="valide"))  # fmt: skip
            s.add(ExtractionField(tenant_id=1, document_id=i, name="nom", value="x"))
        s.commit()
    sent: list[str] = []
    monkeypatch.setattr(delivery, "post_json", lambda url, payload, timeout=20: sent.append(payload["type"]))
    monkeypatch.setattr(delivery, "log_action", lambda *a, **k: None)  # journal d'audit : PostgreSQL seulement
    monkeypatch.setattr(export, "SessionLocal", make_session)  # envoi automatique sur la base de test
    return make_session, sent


def send(make_session, doc_id, integ_id=1):
    with make_session() as db:
        return delivery.deliver(db, db.get(Integration, integ_id), db.get(Document, doc_id), 1)


def deliveries(make_session):
    with make_session() as db:
        return db.query(IntegrationDelivery).count()


def test_allowed_invoice_is_sent(env):
    make_session, sent = env
    assert send(make_session, 1)["ok"] is True and sent == ["facture"]


@pytest.mark.parametrize("doc_id", [2, 3], ids=["cv", "releve_bancaire"])
def test_unauthorized_types_are_blocked(env, doc_id):
    make_session, sent = env
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, doc_id)
    assert e.value.status == 422
    assert e.value.detail["message"] == "Ce type de document n'est pas autorisé pour cette intégration."
    assert sent == [] and deliveries(make_session) == 0  # ni transmission, ni ligne d'historique


def test_allowed_document_is_sent_automatically(env):
    make_session, sent = env
    export.push_to_integrations(1)
    assert sent == ["facture"] and deliveries(make_session) == 1


@pytest.mark.parametrize("doc_id", [2, 3], ids=["cv", "releve_bancaire"])
def test_automatic_sending_cannot_bypass_the_control(env, doc_id):
    make_session, sent = env
    export.push_to_integrations(doc_id)
    assert sent == [] and deliveries(make_session) == 0


def test_template_type_is_allowed_even_without_explicit_choice(env):
    make_session, sent = env
    with make_session() as db:
        db.add(ErpTemplate(id=1, tenant_id=1, name="Modèle", erp="generique", doc_type="releve_bancaire", rows=[]))
        integ = db.get(Integration, 1)
        integ.doc_types, integ.template_id = [], 1
        integ.sensitive_types = ["releve_bancaire"]  # donnée sensible : autorisation explicite exigée
        db.commit()
    assert send(make_session, 3)["ok"] is True
    with pytest.raises(delivery.DeliveryFailed):
        send(make_session, 1)  # la facture n'est plus choisie : bloquée


def test_integration_without_any_type_sends_nothing(env):
    make_session, sent = env
    with make_session() as db:
        db.get(Integration, 1).doc_types = []
        db.commit()
    for doc_id in DOCS:
        with pytest.raises(delivery.DeliveryFailed):
            send(make_session, doc_id)
    assert sent == []
