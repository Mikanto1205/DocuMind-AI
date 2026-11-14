"""Tests d'intégration : base PostgreSQL DÉDIÉE obligatoire (le nom doit contenir « documind_test »).

    docker run -d --name documind-pg-test -e POSTGRES_USER=documind -e POSTGRES_PASSWORD=test_pwd_local \
        -e POSTGRES_DB=documind_test -p 55432:5432 postgres:16-alpine
    $env:DATABASE_URL="postgresql+psycopg://documind:test_pwd_local@localhost:55432/documind_test"
    python -m pytest tests/integration -v
"""

import os
import tempfile

import pytest

TEST_DB = "documind_test" in os.environ.get("DATABASE_URL", "")

if TEST_DB:
    # Dossiers temporaires : ne jamais toucher aux fichiers ni au dossier surveillé réels
    _tmp = tempfile.mkdtemp(prefix="documind_it_")
    os.environ.update(
        {
            "UPLOAD_DIR": os.path.join(_tmp, "uploads"),
            "INBOX_DIR": os.path.join(_tmp, "inbox"),
            "FRAUD_ML_MODEL_PATH": os.path.join(_tmp, "models", "fraud.joblib"),
            "S3_ENABLED": "false",
            "KAFKA_ENABLED": "false",
            "IMAP_HOST": "",
            "EMBED_ENABLED": "false",
            "GROQ_API_KEY": "",  # pas d'appel réseau ni de quota consommé : extraction heuristique
            "ENVIRONMENT": "development",
            "LOGIN_MAX_ATTEMPTS": "5",
        }
    )


def pytest_collection_modifyitems(config, items):
    if TEST_DB:
        return
    skip = pytest.mark.skip(reason="DATABASE_URL de test (documind_test) non définie")
    for item in items:
        if "integration" in str(item.fspath):
            item.add_marker(skip)
