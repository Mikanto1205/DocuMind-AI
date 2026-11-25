"""Client Groq, sans réseau : réponses simulées par un transport httpx."""

import json

import httpx
import pytest

from app.core.config import settings
from app.features.assistant import embeddings
from app.features.extraction import llm

CLE = "gsk_cle_de_test"
OK_BODY = {"choices": [{"message": {"content": '{"fields": {}}'}}], "usage": {"prompt_tokens": 1}}


@pytest.fixture
def groq(monkeypatch):
    """Rejoue les réponses données et garde les requêtes reçues."""
    monkeypatch.setattr(settings, "GROQ_API_KEY", CLE)
    monkeypatch.setattr(settings, "GROQ_MODE", "actif")
    monkeypatch.setattr(llm.guard, "trace", lambda *a: None)
    monkeypatch.setattr(llm.time, "sleep", lambda s: sleeps.append(s))
    sleeps: list[float] = []
    calls: list[httpx.Request] = []

    def install(*responses: httpx.Response):
        queue = list(responses)

        def post(url, headers=None, json=None, timeout=None):
            calls.append(httpx.Request("POST", url, headers=headers, json=json))
            return queue.pop(0)

        monkeypatch.setattr(llm.httpx, "post", post)
        return calls, sleeps

    return install


def _chat():
    return llm._chat([{"role": "user", "content": "x"}], json_mode=True, temperature=0)


def test_appel_groq(groq):
    calls, _ = groq(httpx.Response(200, json=OK_BODY))
    assert _chat() == '{"fields": {}}'
    req = calls[0]
    assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert req.headers["authorization"] == f"Bearer {CLE}"
    body = json.loads(req.content)
    assert body["model"] == settings.GROQ_MODEL
    assert body["response_format"] == {"type": "json_object"}


def test_quota_minute_attendu_puis_reessaye(groq):
    calls, sleeps = groq(httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200, json=OK_BODY))
    assert _chat() == '{"fields": {}}'
    assert len(calls) == 2 and sleeps == [7]


def test_quota_journalier_sans_attente(groq):
    calls, sleeps = groq(httpx.Response(429, headers={"retry-after": "3600"}))
    with pytest.raises(RuntimeError, match="Quota Groq"):
        _chat()
    assert len(calls) == 1 and sleeps == []


def test_panne_abandonnee_apres_les_essais(groq):
    calls, _ = groq(*[httpx.Response(503) for _ in range(llm.RETRIES)])
    with pytest.raises(RuntimeError, match="HTTP 503"):
        _chat()
    assert len(calls) == llm.RETRIES


def test_lot_attend_le_quota_mais_pas_l_assistant(groq):
    calls, sleeps = groq(*[httpx.Response(429, headers={"retry-after": "60"}) for _ in range(llm.RETRIES)])
    with pytest.raises(RuntimeError, match="Quota Groq"):
        llm.ask_llm("question", "", "")
    assert len(calls) == llm.ASK_RETRIES and sleeps == [60]


def test_json_invalide_recupere(groq):
    error = {"error": {"code": "json_validate_failed", "failed_generation": '{"fields": {"a"'}}
    groq(httpx.Response(400, json=error))
    assert _chat() == '{"fields": {"a"'


def test_erreur_sans_la_cle(groq):
    groq(httpx.Response(401, json={"error": {"message": "Invalid API Key"}}))
    with pytest.raises(RuntimeError) as exc:
        _chat()
    assert CLE not in str(exc.value)


def test_cle_manquante(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        _chat()
    assert llm.check_groq()["ok"] is False


def test_etat_groq(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", CLE)
    monkeypatch.setattr(settings, "GROQ_MODEL", "m1")
    response = httpx.Response(200, json={"data": [{"id": "m1", "active": True}, {"id": "m2", "active": False}]})
    monkeypatch.setattr(llm.httpx, "get", lambda *a, **k: response)
    monkeypatch.setattr(settings, "GROQ_MODE", "simulation")
    monkeypatch.setattr(settings, "GROQ_DISABLED_TENANTS", "")
    state = llm.check_groq()
    assert state["ok"] and state["configured_model"] == "m1" and state["model_available"]
    assert state["mode"] == "simulation" and "facture" in state["allowed_types"]
    assert CLE not in str(state)
    monkeypatch.setattr(settings, "GROQ_MODEL", "m2")
    assert llm.check_groq()["model_available"] is False
    monkeypatch.setattr(llm.httpx, "get", lambda *a, **k: httpx.Response(401))
    assert "refusée" in llm.check_groq()["error"]


def test_embeddings_desactives_par_defaut(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_ENABLED", True)
    monkeypatch.setattr(settings, "EMBED_BASE_URL", "")
    assert embeddings.enabled() is False
    assert embeddings.search(None, "question") == []


def test_embeddings_compatibles_openai(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_BASE_URL", "https://exemple.test/v1/")
    monkeypatch.setattr(settings, "EMBED_MODEL", "m")
    seen = {}

    def post(url, headers=None, timeout=None, json=None):
        seen["url"] = url
        data = [{"index": 1, "embedding": [0, 2]}, {"index": 0, "embedding": [3, 0]}]
        return httpx.Response(200, json={"data": data}, request=httpx.Request("POST", url))

    monkeypatch.setattr(embeddings.httpx, "post", post)
    assert embeddings._embed(["a", "b"]) == [[1.0, 0.0], [0.0, 1.0]]
    assert seen["url"] == "https://exemple.test/v1/embeddings"


def test_modele_adopte_utilise_par_l_extraction(groq, monkeypatch):
    """Après une adoption (configuration active du tenant), l'appel Groq part avec le modèle adopté, pas .env."""
    from app.core.tenant_context import tenant_scope
    from app.features.extraction import ai_config

    monkeypatch.setattr(ai_config, "adopted_model", lambda tid: "modele-adopte" if tid == 7 else None)
    calls, _ = groq(httpx.Response(200, json=OK_BODY), httpx.Response(200, json=OK_BODY))
    with tenant_scope(7):
        _chat()
    with tenant_scope(8):  # autre tenant, sans adoption : modèle du serveur
        _chat()
    assert json.loads(calls[0].content)["model"] == "modele-adopte"
    assert json.loads(calls[1].content)["model"] == settings.GROQ_MODEL
