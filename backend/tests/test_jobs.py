from app.core import kafka as kafka_service
from app.core.config import settings
from app.features.documents.router import _tsquery
from app.features.extraction import jobs


def test_tsquery_prefixes_sans_injection():
    assert _tsquery("ACME Madag") == "acme:* & madag:*"
    assert _tsquery("FA-2026-001") == "fa:* & 2026:* & 001:*"
    assert _tsquery("x' | !y:* & (z") == "x:* & y:* & z:*"  # opérateurs tsquery retirés
    assert _tsquery("  -- ") is None


def test_enqueue_pool_local_si_kafka_desactive(monkeypatch):
    sent, submitted = [], []
    monkeypatch.setattr(settings, "KAFKA_ENABLED", False)
    monkeypatch.setattr(kafka_service, "enqueue_process", lambda d: sent.append(d) or True)
    monkeypatch.setattr(jobs._pool, "submit", lambda fn, d: submitted.append(d))
    jobs.enqueue(7)
    assert sent == [] and submitted == [7]


def test_enqueue_kafka_puis_repli_local(monkeypatch):
    submitted = []
    monkeypatch.setattr(settings, "KAFKA_ENABLED", True)
    monkeypatch.setattr(jobs._pool, "submit", lambda fn, d: submitted.append(d))
    monkeypatch.setattr(kafka_service, "enqueue_process", lambda d: True)
    jobs.enqueue(1)
    assert submitted == []  # confié à Kafka
    monkeypatch.setattr(kafka_service, "enqueue_process", lambda d: False)
    jobs.enqueue(2)
    assert submitted == [2]  # Kafka injoignable : traité localement


def test_message_rejoue_ignore(monkeypatch):
    processed = []
    monkeypatch.setattr(jobs, "_pending_tenant", lambda d: None)  # document déjà validé ou supprimé
    monkeypatch.setattr(jobs, "process_document", processed.append)
    jobs.run(3)
    assert processed == []
