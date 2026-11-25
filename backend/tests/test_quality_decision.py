"""Validation avant adoption : comparaison sur champs communs, garde-fous d'adoption, modèle actif."""

from types import SimpleNamespace

from app.core.config import settings
from app.features.extraction import ai_config
from app.features.quality.decision import _adoption_blocker, compare


def run(rid, fields, mode="complet", model="m", precision=90.0, status="done", total=2, decision=None, predicted=None):
    details = [
        {
            "case_id": cid,
            "name": f"doc{cid}",
            "doc_type": "facture",
            "predicted_type": (predicted or {}).get(cid, "facture"),
            "error": None,
            "fields": {f: {"expected": "x", "got": "x" if ok else "y", "ok": ok} for f, ok in fs.items()},
        }
        for cid, fs in fields.items()
    ]
    return SimpleNamespace(
        id=rid, mode=mode, model=model, precision=precision, status=status, total=total, details=details,
        decision=decision, summary={}, classification_accuracy=100.0, started_at=None,
    )  # fmt: skip


def test_compare_detects_improvement_and_regression_on_common_fields():
    base = run(1, {1: {"date": False, "tva": True}, 2: {"date": False}})
    cand = run(2, {1: {"date": True, "tva": True}, 2: {"date": True}, 3: {"date": False}})  # cas 3 : hors base
    c = compare(base, cand)
    assert c["status"] == "amelioration" and c["common_fields"] == 3
    assert c["improved_count"] == 2 and c["regressed_count"] == 0
    worse = compare(cand, base)
    assert worse["status"] == "regression" and worse["regressed_count"] == 2


def test_compare_without_common_fields_is_insufficient():
    assert compare(run(1, {1: {"a": True}}), run(2, {2: {"a": True}}))["status"] == "insuffisant"
    assert compare(None, run(2, {1: {"a": True}}))["status"] == "insuffisant"


def test_compare_lists_classification_changes():
    base = run(1, {1: {"a": True}})
    cand = run(2, {1: {"a": True}}, predicted={1: "recu"})
    assert compare(base, cand)["classification_changes"][0]["after"] == "recu"


def test_adoption_blockers():
    prod = run(1, {1: {"a": True}})
    ok = run(2, {1: {"a": True}})
    assert _adoption_blocker(prod, ok, compare(prod, ok)) is None
    assert "heuristique" in _adoption_blocker(prod, run(3, {1: {"a": True}}, mode="heuristique", model=None), {})
    assert "pas terminée" in _adoption_blocker(prod, run(4, {}, status="running", precision=None), {})
    assert "déjà en production" in _adoption_blocker(prod, prod, {})
    # Adoptée autrefois mais plus en production : de nouveau adoptable ; active : refusée
    former = run(5, {1: {"a": True}}, decision="adoptee")
    assert _adoption_blocker(prod, former, compare(prod, former), active_run_id=1) is None
    assert "déjà en production" in _adoption_blocker(prod, former, {}, active_run_id=5)


def test_active_model_defaults_to_server_setting_without_tenant():
    assert ai_config.active_model() == settings.GROQ_MODEL
    assert ai_config.prompt_version().startswith("p-")
