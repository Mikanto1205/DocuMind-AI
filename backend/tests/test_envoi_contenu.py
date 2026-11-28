"""Aucun document sans donnée métier exploitable ne peut être transmis comme une opération réussie."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.features.documents.models import Document, ExtractionField
from app.features.integrations import delivery, export
from app.features.integrations.models import Integration, IntegrationDelivery
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "erp_templates", "integrations",
          "integration_deliveries", "validation_events")  # fmt: skip
MAPPING = [
    {"target": "invoice_number", "source": "numero_facture", "type": "texte", "required": False},
    {"target": "total_amount", "source": "montant_ttc", "type": "nombre", "required": False},
]
DOCS = {
    1: ("facture", {"numero_facture": "FA-2026-001", "montant_ttc": "1 200 000"}),  # exploitable
    2: ("facture", {"numero_facture": "", "montant_ttc": "  "}),  # valeurs vides seulement
    3: ("facture", {}),  # aucun champ
}


# --- Contrôle du contenu ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [{}, [], None, {"a": "", "b": None, "c": "  ", "d": [], "e": {}, "f": {"g": ""}},
     {"id": "6f1c…", "type": "cv", "fichier": "cv.pdf", "statut": "valide", "confiance": 0.9}],
    ids=["objet_vide", "liste_vide", "nul", "valeurs_vides", "identifiants_techniques"],
)  # fmt: skip
def test_contents_without_business_data_are_refused(content):
    assert delivery.business_data(content) == {}


def test_business_data_is_kept():
    data = {"id": "x", "type": "facture", "invoice_number": "FA-1", "total_amount": 0, "vide": ""}
    assert delivery.business_data(data) == {"invoice_number": "FA-1", "total_amount": 0}


# --- Transmissions ----------------------------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    make_session = sessionmaker(bind=engine)
    with make_session() as s:
        s.add(Tenant(id=1, name="A", slug="a"))
        s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
        s.add(Integration(id=1, tenant_id=1, name="ERP", kind="erp", url="https://erp.example.test/in", enabled=True,
                          auto_send=True, doc_types=["facture", "cv"], mapping_rows=MAPPING))  # fmt: skip
        s.add(Integration(id=2, tenant_id=1, name="Webhook", kind="webhook", url="https://hook.example.test/in",
                          enabled=True, doc_types=["facture", "cv"]))  # sans mapping  # fmt: skip
        for i, (t, fields) in DOCS.items():
            s.add(Document(id=i, tenant_id=1, filename=f"d{i}.pdf", stored_path="x", mime_type="application/pdf",
                           size_bytes=1, sha256=f"{i:064d}", doc_type=t, status="valide"))  # fmt: skip
            for k, v in fields.items():
                s.add(ExtractionField(tenant_id=1, document_id=i, name=k, value=v))
        s.commit()
    sent: list[dict] = []
    monkeypatch.setattr(delivery, "post_json", lambda url, payload, timeout=20: sent.append(payload))
    monkeypatch.setattr(delivery, "log_action", lambda *a, **k: None)  # journal d'audit : PostgreSQL seulement
    monkeypatch.setattr(export, "SessionLocal", make_session)
    return make_session, sent


def send(make_session, doc_id, integ_id):
    with make_session() as db:
        return delivery.deliver(db, db.get(Integration, integ_id), db.get(Document, doc_id), 1)


def history(make_session):
    with make_session() as db:
        return [(d.ok, d.auto) for d in db.query(IntegrationDelivery).order_by(IntegrationDelivery.id)]


def test_document_with_business_data_is_sent(env):
    make_session, sent = env
    assert send(make_session, 1, 1)["ok"] is True
    assert len(sent) == 1 and history(make_session) == [(True, False)]


def test_integration_without_mapping_never_sends(env):
    make_session, sent = env  # 5e correction : sans champs autorisés, le contrôle bloque tout envoi
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, 1, 2)
    assert e.value.detail["code"] == "champs_non_configures" and sent == []


@pytest.mark.parametrize("doc_id", [2, 3], ids=["valeurs_vides", "aucun_champ"])
def test_document_without_business_data_is_blocked(env, doc_id):
    make_session, sent = env
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, doc_id, 1)
    assert e.value.status == 422 and e.value.detail["code"] == "contenu_vide"
    assert e.value.detail["message"].startswith("Le document ne contient pas assez d'informations")
    assert sent == []  # rien n'est transmis
    assert history(make_session) == [(False, False)]  # tentative enregistrée comme échec, jamais comme succès


def test_preview_explains_the_missing_content(env):
    make_session, _ = env
    with make_session() as db:
        p = delivery.preview(db.get(Document, 2), db.get(Integration, 1))
    assert p["ready"] is False and p["errors"][-1]["code"] == "contenu_vide"


def test_automatic_sending_applies_the_same_protection(env):
    make_session, sent = env
    export.push_to_integrations(2)  # facture vide : bloquée (seul l'ERP est en envoi automatique)
    assert sent == [] and history(make_session) == [(False, True)]
    export.push_to_integrations(1)  # facture exploitable : transmise automatiquement
    assert len(sent) == 1 and history(make_session)[-1] == (True, True)
