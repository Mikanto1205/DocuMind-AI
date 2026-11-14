"""Contrôle des envois vers Groq, sans réseau ni base : le journal d'audit est simulé."""

import json

import httpx
import pytest

from app.core.config import settings
from app.features.extraction import llm
from app.features.extraction import llm_guard as guard

FACTURE = (
    "FACTURE N° FA-1\nFournisseur : ACME\nIBAN : MG46 0000 5030 0712 3456 7890 182\n"
    "Contact : compta@acme.mg, +261 34 12 345 67\nMontant TTC : 1 344 000 Ar\nDate : 10/10/2025"
)


@pytest.fixture
def traces(monkeypatch):
    seen: list[tuple] = []
    monkeypatch.setattr(guard, "trace", lambda action, doc, details: seen.append((action, doc, details)))
    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(settings, "GROQ_MODE", "actif")
    monkeypatch.setattr(settings, "GROQ_DISABLED_TENANTS", "")
    monkeypatch.setattr(settings, "GROQ_MASK_NAMES", False)
    monkeypatch.setattr(llm, "_examples", lambda *a: "")
    return seen


def _reply(monkeypatch, content: dict | str):
    sent: list[dict] = []
    text = content if isinstance(content, str) else json.dumps(content)

    def post(url, headers=None, json=None, timeout=None):
        sent.append(json)
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    monkeypatch.setattr(llm.httpx, "post", post)
    return sent


@pytest.mark.parametrize(
    "text,allowed",
    [
        (FACTURE, True),
        ("BON DE LIVRAISON N° 12\nQuantité : 3", True),
        ("Reçu\nMontant : 100", True),
        ("FACTURE N° 2\nFormation des équipes et contrat de maintenance", True),  # le titre prime sur le corps
        ("CONTRAT DE PRESTATION\nEntre les soussignés", False),
        ("BULLETIN DE PAIE\nSalaire net : 500", False),
        ("Note interne sans titre reconnu", False),  # doute : reste en local
        ("03/11/2026\nAnalytique\nNous citons une facture, un reçu et un bon de livraison", False),
        ("Société ACME\nVeuillez régler la facture ci-dessous\nTotal : 100", True),
        ("Bonjour,\nveuillez trouver ci-joint les pièces", False),
        ("FACTURE N° 3\nPasseport de M. X joint", False),  # la mention sensible prime sur le titre
        ("FACTURE N° 4\nNuméro de Sécurité sociale : 1 85", False),
    ],
)
def test_politique_par_type(text, allowed):
    assert (guard.blocked_reason(text) is None) is allowed


def test_type_enregistre():
    assert guard.blocked_reason("texte", "facture") is None
    assert "cv" in guard.blocked_reason("texte", "cv")


def test_masquage_et_retablissement():
    m = guard.Masker()
    masked = m.mask(FACTURE)
    for secret in ("MG46", "compta@acme.mg", "+261"):
        assert secret not in masked
    # Les montants et les dates restent lisibles par le modèle
    assert "1 344 000" in masked and "10/10/2025" in masked
    assert m.counts == {"IBAN": 1, "EMAIL": 1, "TEL": 1}
    assert m.unmask({"iban": ["[IBAN_1]"], "x": 0.9}) == {"iban": ["MG46 0000 5030 0712 3456 7890 182"], "x": 0.9}
    assert m.unmask("a [NOM_9] b") == "a  b"  # jeton inventé par le modèle


def test_meme_valeur_meme_jeton():
    m = guard.Masker()
    assert m.mask("a@b.mg puis a@b.mg") == "[EMAIL_1] puis [EMAIL_1]"


def test_masquage_noms_avec_modele_local(monkeypatch, traces):
    class Ent:
        text, label_ = "Jean Rakoto", "PER"

    class Doc:
        ents = [Ent()]

    monkeypatch.setattr(settings, "GROQ_MASK_NAMES", True)
    monkeypatch.setattr(guard, "_load_ner", lambda: lambda text: Doc())
    m = guard.Masker()
    assert m.mask("Signé Jean Rakoto") == "Signé [NOM_1]"
    assert m.unmask("[NOM_1]") == "Jean Rakoto"


def test_noms_exiges_sans_modele_rien_ne_part(monkeypatch, traces):
    sent = _reply(monkeypatch, {})

    def missing():
        raise ImportError("spacy")

    monkeypatch.setattr(settings, "GROQ_MASK_NAMES", True)
    monkeypatch.setattr(guard, "_load_ner", missing)
    with pytest.raises(ImportError):
        llm.extract_with_llm(FACTURE, use_examples=False)
    assert sent == [] and traces == []


def test_groq_ne_recoit_que_le_texte_masque(monkeypatch, traces):
    answer = {"doc_type": "facture", "fields": {"iban": {"value": "[IBAN_1]", "confidence": 0.9}}}
    sent = _reply(monkeypatch, answer)
    result = llm.extract_with_llm(FACTURE, use_examples=False, document_id=7)
    payload = json.dumps(sent[0], ensure_ascii=False)
    assert "MG46" not in payload and "compta@acme.mg" not in payload
    assert result["fields"]["iban"]["value"] == "MG46 0000 5030 0712 3456 7890 182"
    action, doc, details = traces[0]
    assert action == "llm.send" and doc == 7
    assert details["masques"] == {"IBAN": 1, "EMAIL": 1, "TEL": 1} and len(details["empreinte_sha256"]) == 64
    # Le journal inaltérable ne reçoit aucun contenu du document
    assert "ACME" not in json.dumps(details) and "MG46" not in json.dumps(details)


def test_document_sensible_jamais_envoye(monkeypatch, traces):
    sent = _reply(monkeypatch, {})
    with pytest.raises(guard.LLMBlocked):
        llm.extract_with_llm("CURRICULUM VITAE\nJean Rakoto", document_id=3)
    assert sent == []
    assert traces[0][0] == "llm.blocked" and traces[0][1] == 3


@pytest.mark.parametrize("mode,action", [("simulation", "llm.simulation"), ("coupe", "llm.blocked")])
def test_interrupteur(monkeypatch, traces, mode, action):
    sent = _reply(monkeypatch, {})
    monkeypatch.setattr(settings, "GROQ_MODE", mode)
    with pytest.raises(guard.LLMBlocked):
        llm.extract_with_llm(FACTURE, use_examples=False)
    assert sent == [] and traces[0][0] == action


def test_audit_impossible_rien_ne_part(monkeypatch, traces):
    sent = _reply(monkeypatch, {})

    def broken(*a):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(guard, "trace", broken)
    with pytest.raises(RuntimeError):
        llm.extract_with_llm(FACTURE, use_examples=False)
    assert sent == []


def test_assistant_masque(monkeypatch, traces):
    sent = _reply(monkeypatch, "Voir [EMAIL_1]")
    answer = llm.ask_llm("Quel contact pour a@b.mg ?", "", "")
    assert "a@b.mg" not in json.dumps(sent[0])
    assert answer == "Voir a@b.mg"
    assert traces[0][2]["finalite"] == "assistant"
