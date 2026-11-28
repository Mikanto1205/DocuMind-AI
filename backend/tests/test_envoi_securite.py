"""Webhooks et intégrations JSON : seuls les champs explicitement autorisés partent, jamais le document complet ;
les catégories sensibles (CV, RH, relevés bancaires…) sont bloquées sans autorisation explicite."""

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
CV_FIELDS = [{"target": "candidate_name", "source": "nom", "type": "texte"}]  # seul champ autorisé du CV
INVOICE_FIELDS = [{"target": "invoice_number", "source": "numero_facture", "type": "texte"},
                  {"target": "total_amount", "source": "montant_ttc", "type": "nombre"}]  # fmt: skip
DOCS = {
    1: ("facture", {"numero_facture": "FA-1", "montant_ttc": "1 200", "iban": "MG46 0000 1111", "email": "a@b.mg"}),
    2: ("cv", {"nom": "R. Rakoto", "email": "rakoto@mail.mg", "telephone": "034 00 000 00", "adresse": "Tana"}),
    3: ("releve_bancaire", {"banque": "BNI", "solde_final": "1 000 000", "iban": "MG46 2222"}),
    4: ("bulletin_de_paie", {"salaire_brut": "1 250 000"}),
}


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    make_session = sessionmaker(bind=engine)
    with make_session() as s:
        s.add(Tenant(id=1, name="A", slug="a"))
        s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
        all_types = [t for t, _ in DOCS.values()]
        # Webhook sans mapping (ancienne configuration) et Webhook avec champs choisis
        s.add(Integration(id=1, tenant_id=1, name="Webhook brut", kind="webhook", url="https://h.example.test/a",
                          enabled=True, auto_send=True, doc_types=all_types, sensitive_types=[]))  # fmt: skip
        s.add(Integration(id=2, tenant_id=1, name="Webhook", kind="webhook", url="https://h.example.test/b",
                          enabled=True, auto_send=True, doc_types=all_types, sensitive_types=[],
                          mapping_rows=CV_FIELDS + INVOICE_FIELDS))  # fmt: skip
        for i, (t, fields) in DOCS.items():
            s.add(Document(id=i, tenant_id=1, filename=f"d{i}.pdf", stored_path="x", mime_type="application/pdf",
                           size_bytes=1, sha256=f"{i:064d}", doc_type=t, status="valide"))  # fmt: skip
            for k, v in fields.items():
                s.add(ExtractionField(tenant_id=1, document_id=i, name=k, value=v))
        s.commit()
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(delivery, "post_json", lambda url, payload, timeout=20: sent.append((url[-1], payload)))
    monkeypatch.setattr(delivery, "log_action", lambda *a, **k: None)  # journal d'audit : PostgreSQL seulement
    monkeypatch.setattr(export, "SessionLocal", make_session)
    return make_session, sent


def send(make_session, doc_id, integ_id):
    with make_session() as db:
        return delivery.deliver(db, db.get(Integration, integ_id), db.get(Document, doc_id), 1)


def blocked(make_session, doc_id, integ_id):
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, doc_id, integ_id)
    assert e.value.status == 422 and e.value.detail["message"].startswith("Transmission bloquée pour des raisons")
    return e.value.detail["code"]


def authorize(make_session, integ_id, *types):
    with make_session() as db:
        db.get(Integration, integ_id).sensitive_types = list(types)
        db.commit()


def test_webhook_without_mapping_never_sends_the_full_document(env):
    make_session, sent = env
    assert blocked(make_session, 1, 1) == "champs_non_configures"
    assert sent == []


@pytest.mark.parametrize("doc_id", [2, 3, 4], ids=["cv", "releve_bancaire", "bulletin_de_paie"])
def test_sensitive_documents_are_blocked_by_default(env, doc_id):
    make_session, sent = env
    assert blocked(make_session, doc_id, 2) == "donnees_sensibles"
    assert sent == []
    with make_session() as db:  # aucune ligne d'historique, aucune valeur du document conservée
        assert db.query(IntegrationDelivery).count() == 0


def test_hr_documents_are_recognised_by_the_existing_hr_taxonomy():
    doc = Document(doc_type="contrat", doc_type_label=None, filename="contrat.pdf",
                   ocr_text="CONTRAT DE TRAVAIL À DURÉE INDÉTERMINÉE\nEntre la société et M. Rakoto")  # fmt: skip
    doc.fields = []
    assert delivery.is_sensitive(doc) is True


def test_authorized_sensitive_type_sends_only_the_selected_fields(env):
    make_session, sent = env
    authorize(make_session, 2, "cv")
    assert send(make_session, 2, 2)["ok"] is True
    [(_, payload)] = sent
    assert payload["candidate_name"] == "R. Rakoto"
    assert set(payload) <= {"id", "type", "candidate_name", "invoice_number", "total_amount"}
    for value in ("rakoto@mail.mg", "034 00 000 00", "Tana"):  # champs non autorisés : jamais transmis
        assert value not in repr(payload)


def test_authorization_is_per_type(env):
    make_session, sent = env
    authorize(make_session, 2, "cv")
    assert blocked(make_session, 3, 2) == "donnees_sensibles"  # relevé bancaire : toujours bloqué


def test_no_unauthorized_field_leaves_with_an_ordinary_document(env):
    make_session, sent = env
    send(make_session, 1, 2)
    [(_, payload)] = sent
    assert set(payload) == {"id", "type", "invoice_number", "total_amount"}
    assert "MG46" not in repr(payload) and "a@b.mg" not in repr(payload)


def test_automatic_sending_applies_the_same_restrictions(env):
    make_session, sent = env
    for doc_id in (2, 3, 4):
        export.push_to_integrations(doc_id)
    assert sent == []  # documents sensibles : rien, ni vers le Webhook brut ni vers le Webhook configuré
    export.push_to_integrations(1)
    assert [url for url, _ in sent] == ["b"]  # facture : seulement le Webhook aux champs choisis
    authorize(make_session, 2, "cv")
    export.push_to_integrations(2)
    assert [set(p) for _, p in sent][-1] <= {"id", "type", "candidate_name", "invoice_number", "total_amount"}


def test_errors_kept_in_history_contain_no_document_values(env):
    make_session, _ = env
    with make_session() as db:
        f = db.query(ExtractionField).filter_by(document_id=1, name="montant_ttc").one()
        f.value = "MONTANT-CONFIDENTIEL-XYZ"  # valeur non numérique : conversion impossible
        db.commit()
    with pytest.raises(delivery.DeliveryFailed) as e:
        send(make_session, 1, 2)
    assert e.value.detail["code"] == "mapping_invalide"
    with make_session() as db:
        error = db.query(IntegrationDelivery).one().error
    assert "total_amount" in error and "CONFIDENTIEL" not in error
