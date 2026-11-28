"""Protection contre la double transmission d'un même document vers une même intégration."""

import threading
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.features.documents.models import Document, ExtractionField
from app.features.integrations import delivery
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "erp_templates", "integrations",
          "integration_deliveries", "validation_events")  # fmt: skip


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Base SQLite sur fichier (partagée entre threads), une intégration JSON et un document validé."""
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    make_session = sessionmaker(bind=engine)
    with make_session() as s:
        s.add(Tenant(id=1, name="A", slug="a"))
        s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
        s.add(Integration(id=1, tenant_id=1, name="ERP", kind="erp", url="https://erp.example.test/in", enabled=True,
                          doc_types=["facture"],
                          mapping_rows=[{"target": "invoice_number", "source": "numero_facture", "type": "texte"}]))
        s.add(Document(id=1, tenant_id=1, filename="f.pdf", stored_path="x", mime_type="application/pdf",
                       size_bytes=1, sha256="0" * 64, doc_type="facture", status="valide"))  # fmt: skip
        s.add(ExtractionField(tenant_id=1, document_id=1, name="numero_facture", value="FA-1"))
        s.commit()
    sent: list[str] = []
    state = {"fail": False, "delay": 0.0}

    def fake_post(url, payload, timeout=20):  # le système cible : compte les transmissions réelles
        time.sleep(state["delay"])
        if state["fail"]:
            raise delivery.httpx.ConnectError("refusé")
        sent.append(payload["id"])

    monkeypatch.setattr(delivery, "post_json", fake_post)
    monkeypatch.setattr(delivery, "log_action", lambda *a, **k: None)  # journal d'audit : PostgreSQL seulement
    return make_session, sent, state


def send(make_session, **kw):
    with make_session() as db:
        integ, doc = db.get(Integration, 1), db.get(Document, 1)
        return delivery.deliver(db, integ, doc, 1, **kw)


def history(make_session):
    with make_session() as db:
        return [(d.ok, d.resend) for d in db.query(IntegrationDelivery).order_by(IntegrationDelivery.id)]


def test_first_transmission_is_allowed(env):
    make_session, sent, _ = env
    assert send(make_session)["ok"] is True
    assert len(sent) == 1 and history(make_session) == [(True, False)]


def test_second_identical_transmission_is_blocked(env):
    make_session, sent, _ = env
    send(make_session)
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session)
    assert e.value.status == 409
    assert e.value.detail["message"] == "Ce document a déjà été transmis à cette intégration."
    assert e.value.detail["code"] == "deja_transmis"
    assert len(sent) == 1 and history(make_session) == [(True, False)]  # rien envoyé, rien d'écrasé


def test_confirmed_resend_is_allowed_and_recorded(env):
    make_session, sent, _ = env
    send(make_session)
    send(make_session, force=True)
    assert len(sent) == 2
    assert history(make_session) == [(True, False), (True, True)]  # deux lignes : l'ancienne transmission est gardée


def test_automatic_sending_never_resends(env):
    make_session, sent, _ = env
    send(make_session)
    with pytest.raises(delivery.DeliveryFailed):
        send(make_session, auto=True)
    assert len(sent) == 1


def test_failed_transmission_can_be_retried_normally(env):
    make_session, sent, state = env
    state["fail"] = True
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session)
    assert e.value.status == 502
    state["fail"] = False
    assert send(make_session)["ok"] is True  # un échec ne compte pas comme transmission
    assert len(sent) == 1 and history(make_session) == [(False, False), (True, False)]


def test_two_simultaneous_requests_send_only_once(env):
    make_session, sent, state = env
    state["delay"] = 0.3  # la première transmission est en cours quand la seconde arrive
    outcomes: list = []

    def worker():
        try:
            outcomes.append(send(make_session)["ok"])
        except delivery.DeliveryFailed as exc:
            outcomes.append(exc.status)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes, key=str) == [409, True]
    assert len(sent) == 1 and history(make_session) == [(True, False)]


def test_erp_identifier_is_kept(env, monkeypatch):
    from app.core.config import settings

    make_session, _, _ = env
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "ARATO SERVICES")  # facture fournisseur reçue par l'entreprise
    with make_session() as db:
        db.get(Integration, 1).kind = "odoo"
        db.add(ExtractionField(tenant_id=1, document_id=1, name="client", value="ARATO SERVICES"))
        db.commit()
    monkeypatch.setattr(delivery, "preview", lambda doc, integ: {"ready": True, "values": {}, "payload": {}})
    monkeypatch.setattr(delivery, "odoo_send", lambda values, params: {"ok": True, "erp_id": 4242, "warnings": []})
    monkeypatch.setattr(delivery.connection, "params", lambda integ: {})
    send(make_session)
    with make_session() as db:
        assert db.query(IntegrationDelivery).one().erp_id == "4242"
