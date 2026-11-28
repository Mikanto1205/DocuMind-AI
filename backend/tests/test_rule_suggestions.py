"""Suggestions de règles : détection (règles fixes), anti-doublons, décisions humaines, application ponctuelle."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db_models  # noqa: F401  (enregistre tous les modèles)
from app.core.database import Base
from app.core.tenant_context import tenant_scope
from app.features.documents.models import Document, ExtractionField
from app.features.rules import router as rules_router
from app.features.rules import suggestions as sugg
from app.features.rules.models import BusinessRule, RuleSuggestion
from app.features.rules.schemas import RuleIn, SuggestionAccept, SuggestionRefuse
from app.features.rules.service import evaluate
from app.features.users.models import Tenant, User

TABLES = ("tenants", "users", "documents", "extraction_fields", "business_rules", "rule_suggestions",
          "learning_events")  # fmt: skip
_n = iter(range(1, 10_000))


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in TABLES])
    s = sessionmaker(bind=engine)()
    s.add_all([Tenant(id=1, name="A", slug="a"), Tenant(id=2, name="B", slug="b")])
    s.add(User(id=1, tenant_id=1, email="a@x.mg", full_name="Admin", hashed_password="x", role="admin"))
    s.commit()
    audit: list[tuple] = []
    monkeypatch.setattr(rules_router, "log_action", lambda _db, uid, action, *a, **k: audit.append((action, a)))
    s.audit = audit
    yield s
    s.close()


def doc(db, values: dict, status="valide", doc_type="facture", tid=1, corrected=()):
    i = next(_n)
    d = Document(id=i, tenant_id=tid, filename=f"d{i}.pdf", stored_path="x", mime_type="application/pdf",
                 size_bytes=1, sha256=f"{i:064d}", doc_type=doc_type, status=status)  # fmt: skip
    db.add(d)
    for name, v in values.items():
        db.add(ExtractionField(tenant_id=tid, document_id=i, name=name, value=v,
                               original_value=None if name in corrected else v,
                               status="corrige" if name in corrected else "ok"))  # fmt: skip
    db.commit()
    return d


def history(db, n=5, **values):
    base = {"numero_facture": "FA-2026-001", "montant_ttc": "1000", "iban": "MG46 0000"}
    return [doc(db, {**base, **values, "montant_ttc": str(1000 + 100 * k)}) for k in range(n)]


# --- Détection ------------------------------------------------------------------------------------------------


def test_no_suggestion_without_enough_history(db):
    history(db, n=2)
    d = doc(db, {"numero_facture": "X1", "montant_ttc": "99999"}, status="a_valider")
    assert sugg.analyze(db, d) == []


def test_amount_above_history_proposes_threshold_without_inventing_it(db):
    history(db)
    d = doc(db, {"numero_facture": "FA-2026-009", "montant_ttc": "90000", "iban": "MG46 1"}, status="a_valider")
    out = [s for s in sugg.analyze(db, d) if s.source == "montant"]
    assert len(out) == 1
    s = out[0]
    assert (s.operator, s.value, s.needs_value, s.severity) == ("lte", None, True, "haute")
    assert {e["label"] for e in s.evidence} >= {"Montant de ce document", "Plus élevé déjà validé"}


def test_missing_usual_field_and_format_break(db):
    history(db)
    d = doc(db, {"numero_facture": "12345", "montant_ttc": "1000"}, status="a_valider")  # pas d'IBAN, autre format
    sources = {s.source: s for s in sugg.analyze(db, d)}
    assert sources["champ_manquant"].field == "iban" and sources["champ_manquant"].operator == "required"
    assert sources["format"].field == "numero_facture" and sources["format"].operator == "regex"


def test_human_corrections_suggest_required_field(db):
    for _ in range(3):
        doc(db, {"reference_client": "C-1", "numero_facture": "FA-1"}, corrected=("reference_client",))
    d = doc(db, {"reference_client": "C-2", "numero_facture": "FA-2"}, corrected=("reference_client",))
    s = next(s for s in sugg.analyze(db, d) if s.source == "corrections")
    assert (s.field, s.operator) == ("reference_client", "required")


# --- Anti-doublons et décisions passées ------------------------------------------------------------------------


def test_same_rule_is_proposed_once_and_counts_documents(db):
    history(db)
    d1 = doc(db, {"numero_facture": "FA-2026-010", "montant_ttc": "90000", "iban": "x"}, status="a_valider")
    d2 = doc(db, {"numero_facture": "FA-2026-011", "montant_ttc": "95000", "iban": "x"}, status="a_valider")
    sugg.analyze(db, d1)
    sugg.analyze(db, d2)
    sugg.analyze(db, d2)  # re-traitement du même document : pas de double comptage
    db.commit()
    rows = db.query(RuleSuggestion).filter_by(source="montant").all()
    assert len(rows) == 1 and rows[0].documents_count == 2


def test_existing_equivalent_rule_blocks_suggestion(db):
    history(db)
    db.add(BusinessRule(tenant_id=1, name="Seuil", doc_type="*", field="montant_ttc", operator="lt", value="5000"))
    db.commit()
    d = doc(db, {"numero_facture": "FA-2026-012", "montant_ttc": "90000", "iban": "x"}, status="a_valider")
    assert not [s for s in sugg.analyze(db, d) if s.source == "montant"]


def test_refused_suggestion_is_never_proposed_again_and_source_goes_to_sleep(db):
    history(db)
    for k in range(3):  # trois refus de la même source pour ce type, sans acceptation
        db.add(RuleSuggestion(tenant_id=1, dedup_key=f"facture:autre_{k}:required", source="champ_manquant",
                              name="x", doc_type="facture", field=f"autre_{k}", operator="required",
                              reason="x", status="refusee"))  # fmt: skip
    db.commit()
    d = doc(db, {"numero_facture": "FA-2026-013", "montant_ttc": "1000"}, status="a_valider")
    assert not [s for s in sugg.analyze(db, d) if s.source == "champ_manquant"]


def test_analysis_never_touches_rules_or_document(db):
    history(db)
    d = doc(db, {"numero_facture": "1", "montant_ttc": "90000"}, status="a_valider")
    sugg.analyze(db, d)
    db.commit()
    assert db.query(BusinessRule).count() == 0 and d.status == "a_valider"


# --- Décisions ------------------------------------------------------------------------------------------------


def pending(db):
    history(db)
    d = doc(db, {"numero_facture": "FA-2026-020", "montant_ttc": "90000", "iban": "x"}, status="a_valider")
    sugg.analyze(db, d)
    db.commit()
    return db.query(RuleSuggestion).filter_by(source="montant").one(), d


def rule_body(s, value="50000"):
    return RuleIn(
        name=s.name, field=s.field, operator=s.operator, value=value, severity=s.severity, doc_type=s.doc_type
    )


def test_permanent_acceptance_creates_inactive_rule_by_default(db):
    s, _ = pending(db)
    with tenant_scope(1):
        out = rules_router.accept_suggestion(
            s.uuid, SuggestionAccept(decision="permanente", rule=rule_body(s)), db, db.get(User, 1)
        )
    rule = db.query(BusinessRule).one()
    assert rule.active is False and rule.origin == "suggestion" and rule.value == "50000"
    assert out["suggestion"]["status"] == "acceptee" and out["suggestion"]["modified"] is True
    assert ("rule_suggestion.accept", ("rule_suggestion", s.id, {"name": s.name, "decision": "permanente",
                                        "modifiee": True, "active": False})) in db.audit  # fmt: skip


def test_activation_only_when_explicitly_requested(db):
    s, _ = pending(db)
    with tenant_scope(1):
        rules_router.accept_suggestion(
            s.uuid, SuggestionAccept(decision="permanente", activate=True, rule=rule_body(s)), db, db.get(User, 1)
        )
    assert db.query(BusinessRule).one().active is True


def test_punctual_acceptance_applies_to_this_document_only(db, monkeypatch):
    import app.features.anomalies.service as anomalies

    calls = []
    monkeypatch.setattr(anomalies, "refresh_anomalies", lambda _db, d, cascade=True: calls.append(d.id))
    s, d = pending(db)
    other = doc(db, {"numero_facture": "FA-2026-021", "montant_ttc": "80000"}, status="a_valider")
    with tenant_scope(1):
        rules_router.accept_suggestion(
            s.uuid, SuggestionAccept(decision="ponctuelle", rule=rule_body(s)), db, db.get(User, 1)
        )
    assert db.query(BusinessRule).count() == 0 and calls == [d.id]
    assert len(sugg.punctual_rules(db, d)) == 1 and sugg.punctual_rules(db, other) == []
    values = {f.name: f.value for f in d.fields}
    assert any("montant" in i["message"].lower() for i in evaluate(d.doc_type, values, sugg.punctual_rules(db, d)))
    action, (_, _, details) = db.audit[-1]
    assert action == "rule_suggestion.accept" and details["resultat"] == "anomalie signalée"


def test_threshold_must_be_defined_by_the_user(db):
    s, _ = pending(db)
    with pytest.raises(ValueError):
        rule_body(s, value=None)  # seuil absent : refusé avant toute décision


def test_refusal_is_final_and_traced(db):
    s, _ = pending(db)
    with tenant_scope(1):
        rules_router.refuse_suggestion(s.uuid, SuggestionRefuse(reason="Pas pertinent"), db, db.get(User, 1))
        with pytest.raises(HTTPException) as e:
            rules_router.refuse_suggestion(s.uuid, SuggestionRefuse(), db, db.get(User, 1))
    assert e.value.status_code == 409 and db.query(BusinessRule).count() == 0
    assert db.audit[-1][0] == "rule_suggestion.refuse"


def test_preview_writes_nothing(db):
    s, d = pending(db)
    with tenant_scope(1):
        out = rules_router.preview_suggestion(s.uuid, SimpleNamespace(rule=rule_body(s, "50000")), db, db.get(User, 1))
    assert out["anomaly"]["severity"] == "haute"
    assert any("superviseur" in c for c in out["consequences"])
    assert out["scope"] == {"checked": 1, "flagged": 1}
    assert db.get(RuleSuggestion, s.id).status == "en_attente" and db.query(BusinessRule).count() == 0


def test_other_tenant_cannot_decide(db):
    s, _ = pending(db)
    with tenant_scope(2), pytest.raises(HTTPException) as e:
        rules_router.refuse_suggestion(s.uuid, SuggestionRefuse(), db, db.get(User, 1))
    assert e.value.status_code == 404


def test_permissions():
    from app.core.deps import require_roles

    admin, reader = require_roles("admin"), require_roles("admin", "superviseur")
    assert reader(SimpleNamespace(role="superviseur")).role == "superviseur"
    for check, role in ((admin, "superviseur"), (reader, "operateur"), (reader, "auditeur")):
        with pytest.raises(HTTPException):
            check(SimpleNamespace(role=role))
