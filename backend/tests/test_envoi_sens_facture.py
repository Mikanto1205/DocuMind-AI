"""Sens des factures avant transmission : une facture client ne part jamais vers un connecteur « fournisseurs »."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.config import settings
from app.core.database import Base
from app.features.documents.models import Document, ExtractionField
from app.features.integrations import delivery, export
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "erp_templates", "integrations",
          "integration_deliveries", "validation_events")  # fmt: skip
DOCS = {
    1: ("facture", {"fournisseur": "SOA BUREAUTIQUE SARL", "client": "ARATO SERVICES"}),  # reçue : fournisseur
    2: ("facture", {"fournisseur": "ARATO SERVICES", "client": "ENTREPRISE RAVINALA"}),  # émise : client
    3: ("facture", {"fournisseur": "Le Petit Café", "client": "Hôtel Colbert"}),  # organisation absente : incertain
    4: ("facture", {"fournisseur": "ARATO SERVICES", "client": "ARATO SERVICES"}),  # des deux côtés : incertain
    5: ("facture", {"fournisseur": "MADA BUREAUTIQUE", "nif_client": "4001234567"}),  # reconnue par son NIF
    6: ("recu", {"commercant": "Le Petit Café"}),  # autre type : non concerné
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "ARATO SERVICES, 4001234567")
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    make_session = sessionmaker(bind=engine)
    with make_session() as s:
        s.add(Tenant(id=1, name="A", slug="a"))
        s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
        s.add(Integration(id=1, tenant_id=1, name="Odoo", kind="odoo", enabled=True, auto_send=True,
                          doc_types=["facture", "recu"]))  # fmt: skip
        s.add(Integration(id=2, tenant_id=1, name="Dolibarr", kind="dolibarr", enabled=True, doc_types=["facture"]))
        s.add(Integration(id=3, tenant_id=1, name="ERP", kind="erp", url="https://erp.example.test/in",
                          enabled=True, doc_types=["facture"]))  # fmt: skip
        for i, (t, fields) in DOCS.items():
            s.add(Document(id=i, tenant_id=1, filename=f"d{i}.pdf", stored_path="x", mime_type="application/pdf",
                           size_bytes=1, sha256=f"{i:064d}", doc_type=t, status="valide"))  # fmt: skip
            for k, v in fields.items():
                s.add(ExtractionField(tenant_id=1, document_id=i, name=k, value=v))
        s.commit()
    sent: list[tuple[str, int]] = []

    def connector(kind):
        return lambda values, params: sent.append((kind, values["doc"])) or {"ok": True, "erp_id": 1, "warnings": []}

    monkeypatch.setattr(delivery, "preview", lambda doc, integ: {"ready": True, "values": {"doc": doc.id},
                                                                 "payload": {"id": str(doc.id)}})  # fmt: skip
    monkeypatch.setattr(delivery, "odoo_send", connector("odoo"))
    monkeypatch.setattr(delivery, "dolibarr_send", connector("dolibarr"))
    monkeypatch.setattr(delivery, "post_json", lambda url, payload, timeout=20: sent.append(("json", payload["id"])))
    monkeypatch.setattr(delivery.connection, "params", lambda integ: {})
    monkeypatch.setattr(delivery, "log_action", lambda *a, **k: None)  # journal d'audit : PostgreSQL seulement
    monkeypatch.setattr(export, "SessionLocal", make_session)
    return make_session, sent


def send(make_session, doc_id, integ_id=1):
    with make_session() as db:
        return delivery.deliver(db, db.get(Integration, integ_id), db.get(Document, doc_id), 1)


def blocked(make_session, doc_id, integ_id=1):
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, doc_id, integ_id)
    assert e.value.status == 422
    return e.value.detail


@pytest.mark.parametrize("integ_id", [1, 2], ids=["odoo", "dolibarr"])
def test_supplier_invoice_is_sent(env, integ_id):
    make_session, sent = env
    assert send(make_session, 1, integ_id)["ok"] is True and len(sent) == 1


def test_supplier_invoice_recognised_by_tax_number(env):
    make_session, sent = env
    send(make_session, 5)
    assert sent == [("odoo", 5)]


@pytest.mark.parametrize("integ_id", [1, 2], ids=["odoo", "dolibarr"])
def test_client_invoice_from_our_company_is_blocked(env, integ_id):
    make_session, sent = env
    detail = blocked(make_session, 2, integ_id)
    assert detail["code"] == "facture_client" and "Facture client" in detail["message"]
    assert sent == []  # jamais créée comme facture fournisseur
    with make_session() as db:
        assert db.query(IntegrationDelivery).count() == 0


@pytest.mark.parametrize("doc_id", [3, 4], ids=["organisation_absente", "organisation_des_deux_cotes"])
def test_uncertain_direction_is_blocked_for_review(env, doc_id):
    make_session, sent = env
    detail = blocked(make_session, doc_id)
    assert detail["code"] == "sens_incertain" and detail["message"].startswith("Sens de la facture incertain")
    assert sent == []


def test_without_company_configuration_nothing_is_assumed(env, monkeypatch):
    make_session, sent = env
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "")
    detail = blocked(make_session, 1)  # même une facture fournisseur : sens non vérifiable
    assert detail["code"] == "sens_incertain" and "FINANCE_OWN_NAMES" in detail["message"]
    assert sent == []


def test_automatic_sending_applies_the_same_protection(env):
    make_session, sent = env
    for doc_id in (2, 3, 4):  # client, incertain, incertain
        export.push_to_integrations(doc_id)
    assert sent == []
    export.push_to_integrations(1)  # fournisseur : envoyée automatiquement
    assert sent == [("odoo", 1)]


def test_other_connectors_and_document_types_are_not_blocked(env):
    make_session, sent = env
    send(make_session, 2, integ_id=3)  # JSON générique : pas un connecteur « factures fournisseurs »
    send(make_session, 6)  # reçu vers Odoo : le sens des factures ne s'applique pas
    assert sent == [("json", "2"), ("odoo", 6)]
