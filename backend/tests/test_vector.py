"""Recherche vectorielle : découpage en fragments, confidentialité, adresse du fournisseur, erreurs lisibles."""

from types import SimpleNamespace

import httpx
import pytest

from app.core.config import settings
from app.features.assistant import embeddings as emb


def doc(text, doc_type="facture", fields=None):
    return SimpleNamespace(
        filename="f.pdf", doc_type=doc_type, doc_type_label=None, ocr_text=text,
        fields=[SimpleNamespace(name=k, value=v) for k, v in (fields or {"montant_ttc": "120 000"}).items()],
    )  # fmt: skip


def cfg(url="https://api.openai.com/v1"):
    return emb.Cfg("openai", url, "text-embedding-3-small", "sk-test", "organisation")


def test_chunks_cover_the_whole_text_with_overlap_and_a_header():
    text = " ".join(f"Phrase numéro {i} du contrat de prestation." for i in range(200))
    chunks = emb.chunks_of(doc(text, "contrat"))
    assert chunks[0].startswith("Document « f.pdf »") and "montant_ttc : 120 000" in chunks[0]
    assert len(chunks) > 3 and all(len(c) <= emb.CHUNK_SIZE + 40 for c in chunks[1:])
    assert "Phrase numéro 199" in chunks[-1]  # rien de perdu en fin de texte
    assert emb.digest_of(chunks, "m") == emb.digest_of(emb.chunks_of(doc(text, "contrat")), "m")  # stable


def test_digest_does_not_depend_on_field_load_order():
    a = doc("texte", fields={"nom": "A", "email": "a@x.test", "profession": "B"})
    for i, f in enumerate(a.fields):
        f.id = i + 1
    b = SimpleNamespace(**{**vars(a), "fields": list(reversed(a.fields))})
    assert emb.digest_of(emb.chunks_of(a), "m") == emb.digest_of(emb.chunks_of(b), "m")


def test_chunks_are_capped():
    assert len(emb.chunks_of(doc("mot " * 100000))) == emb.MAX_CHUNKS


def test_external_provider_never_receives_documents_kept_local(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_ALLOWED_TYPES", "facture,bon_commande,bon_livraison,recu")
    cv = doc("Curriculum vitae Jean Dupont expérience formation", "cv")
    assert emb.exclusion_reason(cv, cfg()) is not None
    assert emb.exclusion_reason(cv, cfg("http://localhost:11434/v1")) is None  # fournisseur local : tout indexer


def test_provider_url_guard(monkeypatch):
    monkeypatch.setattr(settings, "EMBED_ALLOW_LOCAL", True)
    assert emb.check_url("http://localhost:11434/v1/") == "http://localhost:11434/v1"
    monkeypatch.setattr(settings, "EMBED_ALLOW_LOCAL", False)
    with pytest.raises(emb.EmbedError):
        emb.check_url("http://localhost:11434/v1")
    with pytest.raises(emb.EmbedError):
        emb.check_url("http://169.254.169.254/latest")  # métadonnées : toujours refusé


@pytest.mark.parametrize(
    ("status", "message"),
    [(401, "Clé API refusée"), (404, "introuvable"), (429, "Quota"), (500, "HTTP 500")],
)
def test_provider_errors_are_readable_and_never_leak_the_key(monkeypatch, status, message):
    monkeypatch.setattr(emb.httpx, "post", lambda *a, **k: httpx.Response(status, json={"error": "x"}))
    result = emb.test_connection(cfg())
    assert result["ok"] is False and message in result["error"] and "sk-test" not in result["error"]


def test_connection_reports_the_real_dimension(monkeypatch):
    def post(url, headers=None, timeout=None, json=None):
        assert headers == {"Authorization": "Bearer sk-test"} and url.endswith("/embeddings")
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1] * 1536}]})

    monkeypatch.setattr(emb.httpx, "post", post)
    monkeypatch.setattr(emb, "check_url", lambda u: u)
    assert emb.test_connection(cfg()) | {"latency_ms": 0} == {
        "ok": True,
        "error": None,
        "dimension": 1536,
        "latency_ms": 0,
    }
