from app.core.config import settings
from app.features.quality import service as reference_service


def test_boucle_desactivee_ne_touche_pas_la_base(monkeypatch):
    monkeypatch.setattr(settings, "LEARNING_TRIGGER", 0)
    monkeypatch.setattr(
        reference_service, "SessionLocal", lambda: (_ for _ in ()).throw(AssertionError("base ouverte"))
    )
    assert reference_service.maybe_start_learning(1) is None


def test_mode_apprentissage_utilise_les_exemples(monkeypatch):
    calls = []
    monkeypatch.setattr(
        reference_service,
        "extract_with_llm",
        lambda text, **kw: calls.append(kw) or {"doc_type": "facture", "fields": {}},
    )
    reference_service.predict("FACTURE", "apprentissage", "m", "cutoff", 42)
    reference_service.predict("FACTURE", "complet", "m", "cutoff", 42)
    assert calls[0]["use_examples"] is True and calls[0]["exclude_id"] == 42 and calls[0]["cutoff"] == "cutoff"
    assert calls[1]["use_examples"] is False  # comparaison de modèles : sans exemples
