"""Scénarios de bout en bout : API + PostgreSQL + OCR. Voir conftest.py pour la base de test."""

import csv
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image, ImageDraw, ImageFont

from tests.integration.conftest import TEST_DB

if not TEST_DB:
    pytest.skip("base de test non configurée", allow_module_level=True)

from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.features.audit.models import AuditLog  # noqa: E402
from app.features.documents.models import Document  # noqa: E402
from app.features.users.models import Tenant, User  # noqa: E402
from app.main import app  # noqa: E402

ADMIN = ("admin@documind.mg", "Admin123!")
STRONG = "Documind-Test-2026!"


def _facture_png(numero: str) -> bytes:
    img = Image.new("RGB", (1400, 700), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)
    for i, line in enumerate(
        [
            f"FACTURE N° {numero}",
            "Fournisseur : ACME Madagascar",
            "Date : 10/10/2025",
            "Montant HT : 1 200 000 Ar",
            "TVA : 144 000 Ar",
            "Montant TTC : 1 344 000 Ar",
        ]
    ):
        d.text((40, 40 + i * 100), line, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _by_uuid(db, model, uid):
    """Ligne désignée par son identifiant public (l'API n'expose plus les clés internes)."""
    return db.query(model).filter(model.uuid == UUID(uid)).one()


def _login(client, email, pwd):
    r = client.post("/api/auth/login", data={"username": email, "password": pwd})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def admin(client):
    return _login(client, *ADMIN)


@pytest.fixture(scope="module")
def other_tenant(client):
    """Second tenant avec son propre admin : sert aux tests de cloisonnement."""
    with SessionLocal() as db:
        t = db.query(Tenant).filter(Tenant.slug == "autre").first()
        if not t:
            t = Tenant(name="Autre client", slug="autre", is_active=True)
            db.add(t)
            db.flush()
            db.add(
                User(
                    tenant_id=t.id,
                    email="admin@autre.mg",
                    full_name="Admin Autre",
                    hashed_password=hash_password(STRONG),
                    role="admin",
                )
            )
            db.commit()
    return _login(client, "admin@autre.mg", STRONG)


@pytest.fixture(scope="module")
def processed_doc(client, admin):
    r = client.post(
        "/api/documents/upload",
        headers=admin,
        files=[("files", ("facture.png", _facture_png("FA-2026-001"), "image/png"))],
    )
    assert r.status_code == 201, r.text
    doc_id = r.json()[0]["id"]
    for _ in range(240):
        status = client.get(f"/api/documents/{doc_id}", headers=admin).json()["status"]
        if status not in ("uploaded", "processing"):
            break
        time.sleep(1)
    assert status == "a_valider", f"statut inattendu : {status}"
    return doc_id


# ───────── Configuration et en-têtes ─────────
def test_sante_et_entetes_de_securite(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    for h in ("X-Content-Type-Options", "X-Frame-Options", "Content-Security-Policy", "Referrer-Policy"):
        assert h in r.headers


def test_tenant_unique_par_defaut():
    with SessionLocal() as db:
        assert db.query(Tenant).filter(Tenant.slug == "demo").count() == 0  # plus de tenant orphelin


# ───────── Authentification ─────────
def test_mauvais_mot_de_passe_puis_verrouillage(client):
    for _ in range(5):
        assert client.post("/api/auth/login", data={"username": "inconnu@x.mg", "password": "x"}).status_code == 401
    r = client.post("/api/auth/login", data={"username": "inconnu@x.mg", "password": "x"})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_sans_jeton_refuse(client):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/metrics").status_code == 401  # avant : erreur 500


def test_jeton_tenant_falsifie_refuse(client, other_tenant):
    with SessionLocal() as db:
        admin = db.query(User).filter(User.email == ADMIN[0]).one()
        other = db.query(Tenant).filter(Tenant.slug == "autre").one()
        forged = create_access_token(str(admin.uuid), "admin", other.id)
    assert client.get("/api/documents", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_politique_mot_de_passe_et_email_unique(client, admin, other_tenant):
    weak = {"email": "faible@documind.mg", "full_name": "Faible", "password": "Admin123", "role": "operateur"}
    assert client.post("/api/users", headers=admin, json=weak).status_code == 422
    dup = {"email": ADMIN[0], "full_name": "Doublon", "password": STRONG, "role": "operateur"}
    assert client.post("/api/users", headers=other_tenant, json=dup).status_code == 409


# ───────── Identifiants publics ─────────
def test_identifiants_publics_uuid(client, admin, processed_doc):
    """L'API n'expose que des UUID ; un identifiant entier (clé interne) est refusé : pas d'énumération."""
    UUID(processed_doc)
    doc = client.get(f"/api/documents/{processed_doc}", headers=admin).json()
    assert doc["fields"] and all(UUID(f["id"]) for f in doc["fields"])
    with SessionLocal() as db:
        internal = _by_uuid(db, Document, processed_doc).id
    assert client.get(f"/api/documents/{internal}", headers=admin).status_code == 422
    assert client.get(f"/api/documents/{UUID(int=1)}", headers=admin).status_code == 404
    assert all(UUID(u["id"]) for u in client.get("/api/users", headers=admin).json())


# ───────── Pipeline complet ─────────
def test_pipeline_et_audit_dans_le_bon_tenant(client, admin, processed_doc):
    doc = client.get(f"/api/documents/{processed_doc}", headers=admin).json()
    assert doc["doc_type"] == "facture"
    assert client.get(f"/api/documents/{processed_doc}/lines", headers=admin).status_code == 200  # avant : 500
    with SessionLocal() as db:
        doc = _by_uuid(db, Document, processed_doc)
        tid = doc.tenant_id
        actions = {
            a
            for (a,) in db.query(AuditLog.action).filter(
                AuditLog.entity_id == doc.id, AuditLog.entity == "document", AuditLog.tenant_id == tid
            )
        }
    assert {"document.upload", "document.processed"} <= actions


def test_fichier_falsifie_refuse(client, admin):
    r = client.post(
        "/api/documents/upload", headers=admin, files=[("files", ("faux.png", b"%PDF-1.7 pas une image", "image/png"))]
    )
    assert r.status_code == 400
    r = client.post(
        "/api/documents/upload", headers=admin, files=[("files", ("x.exe", b"MZ\x90\x00", "application/octet-stream"))]
    )
    assert r.status_code == 415


def test_cloisonnement_documents(client, other_tenant, processed_doc):
    assert client.get(f"/api/documents/{processed_doc}", headers=other_tenant).status_code == 404
    assert client.get(f"/api/documents/{processed_doc}/file", headers=other_tenant).status_code == 404
    assert all(d["id"] != processed_doc for d in client.get("/api/documents", headers=other_tenant).json())


def test_recherche_plein_texte(client, admin, other_tenant, processed_doc):
    def ids(headers, q):
        r = client.get("/api/documents", headers=headers, params={"search": q})
        assert r.status_code == 200, r.text
        return {d["id"] for d in r.json()}

    assert processed_doc in ids(admin, "acme madag")  # préfixes, insensible à la casse
    assert processed_doc in ids(admin, "MADÂGASCAR")  # insensible aux accents (unaccent)
    assert processed_doc in ids(admin, "facture.png")  # nom de fichier
    assert processed_doc not in ids(admin, "introuvablexyz")
    assert processed_doc not in ids(other_tenant, "acme")  # cloisonnement
    assert client.get("/api/documents", headers=admin, params={"search": "' | !:*("}).status_code == 200


def test_boucle_apprentissage_promotion_et_refus(client, admin):
    from app.core.tenant_context import tenant_scope
    from app.features.extraction import fewshot as fewshot_service
    from app.features.notifications.models import Notification
    from app.features.quality import service as reference_service
    from app.features.quality.models import ReferenceRun

    def details(*oks):
        return [{"case_id": i, "fields": {"montant_ttc": {"ok": ok}}} for i, ok in enumerate(oks)]

    with SessionLocal() as db:
        tid = db.query(User.tenant_id).filter(User.email == ADMIN[0]).scalar()
        # La base de test persiste d'une session à l'autre : on repart sans version promue
        db.query(ReferenceRun).filter(ReferenceRun.tenant_id == tid, ReferenceRun.mode == "apprentissage").delete()
        db.commit()
        with tenant_scope(tid):

            def run(oks):
                r = ReferenceRun(
                    tenant_id=tid,
                    mode="apprentissage",
                    status="done",
                    details=details(*oks),
                    precision=round(100 * sum(oks) / len(oks), 1),
                )
                db.add(r)
                db.flush()
                r.summary = reference_service._learning_verdict(db, r, r.details, tid)
                db.commit()
                return r

            first = run([True, False, True, True])
            assert first.verdict == "reference"  # première version : promue d'office
            assert fewshot_service.promoted_cutoff(db, tid) == first.started_at
            worse = run([False, False, True, True])
            assert worse.verdict == "regression" and worse.summary["regressions"] == 1
            assert fewshot_service.promoted_cutoff(db, tid) == first.started_at  # la version précédente reste
            better = run([True, True, True, True])
            assert better.verdict == "ok" and better.summary["previous_id"] == first.id
            assert fewshot_service.promoted_cutoff(db, tid) == better.started_at
            kinds = {
                n.severity
                for n in db.query(Notification).filter(
                    Notification.tenant_id == tid, Notification.kind == "apprentissage"
                )
            }
            assert kinds == {"info", "haute"}
            actions = {
                a
                for (a,) in db.query(AuditLog.action).filter(
                    AuditLog.entity == "reference_run", AuditLog.tenant_id == tid
                )
            }
            assert {"learning.promoted", "learning.rejected"} <= actions
    loop = client.get("/api/insights/learning", headers=admin).json()["loop"]
    assert loop["last_run"]["verdict"] == "ok" and loop["promoted_at"]


def test_rgpd_export_puis_anonymisation(client, admin, other_tenant):
    email = f"rgpd-{int(time.time())}@documind.mg"
    r = client.post(
        "/api/users",
        headers=admin,
        json={"email": email, "full_name": "Rasoa Personne", "password": STRONG, "role": "operateur"},
    )
    assert r.status_code == 201, r.text
    uid = r.json()["id"]
    # Modification (même personne) : e-mail unique, valeurs absentes de l'audit
    assert client.patch(f"/api/users/{uid}", headers=admin, json={"email": ADMIN[0]}).status_code == 409
    new_email = "nouvelle." + email
    r = client.patch(f"/api/users/{uid}", headers=admin, json={"email": new_email.upper(), "full_name": "Rasoa P."})
    assert r.status_code == 200 and r.json()["email"] == new_email and r.json()["full_name"] == "Rasoa P."
    email = new_email
    user = _login(client, email, STRONG)  # connexion journalisée
    client.post("/api/assistant/ask", headers=user, json={"question": "factures de Rasoa Personne ?"})

    assert client.get(f"/api/users/{uid}/export", headers=other_tenant).status_code == 404  # cloisonnement
    exp = client.get(f"/api/users/{uid}/export", headers=admin)
    assert exp.status_code == 200 and "attachment" in exp.headers["content-disposition"]
    data = exp.json()
    assert data["profil"]["email"] == email and {"auth.login", "assistant.ask"} <= {
        a["action"] for a in data["journal_audit"]
    }

    r = client.post(f"/api/users/{uid}/anonymize", headers=admin)
    assert r.status_code == 200 and r.json()["email"] == f"anonyme-{uid}@anonyme.invalid" and not r.json()["is_active"]
    assert client.post("/api/auth/login", data={"username": email, "password": STRONG}).status_code == 401
    assert client.post(f"/api/users/{uid}/anonymize", headers=admin).status_code == 409
    assert client.patch(f"/api/users/{uid}", headers=admin, json={"is_active": True}).status_code == 409
    with SessionLocal() as db:
        me = db.query(User).filter(User.email == ADMIN[0]).one()
        assert client.post(f"/api/users/{me.uuid}/anonymize", headers=admin).status_code == 400
        # Journal inaltérable : ni e-mail, ni nom, ni question en clair pour ce compte
        internal = _by_uuid(db, User, uid).id  # le journal d'audit garde les clés internes (données signées)
        logs = db.query(AuditLog).filter(AuditLog.entity_id == internal, AuditLog.entity == "user").all()
        logs += db.query(AuditLog).filter(AuditLog.user_id == internal).all()
        dump = json.dumps([a.details for a in logs], ensure_ascii=False)
        assert (
            logs and email not in dump and "Rasoa" not in dump and "127.0.0.1" not in dump and "testclient" not in dump
        )
    assert client.get("/api/audit/verify", headers=admin).json().get("ok", True)


def test_qualite_ne_plante_plus(client, admin):
    for url in ("/api/quality/reference", "/api/quality/aliases", "/api/quality/vector", "/api/quality/runs"):
        assert client.get(url, headers=admin).status_code == 200, url  # avant : 500 (colonne tenant_id absente)


# ───────── Injections et SSRF ─────────
def test_webhook_ssrf_refuse(client, admin):
    integ = client.get("/api/integrations", headers=admin).json()[0]["id"]
    for url in ("http://127.0.0.1:8000/api", "http://169.254.169.254/latest/meta-data", "file:///etc/passwd"):
        r = client.patch(f"/api/integrations/{integ}", headers=admin, json={"url": url})
        assert r.status_code == 400, url


def test_regle_redos_refusee(client, admin):
    rule = {"name": "Dangereuse", "field": "numero_facture", "operator": "regex", "value": "(a+)+$"}
    assert client.post("/api/rules", headers=admin, json=rule).status_code == 422


def test_export_csv_sans_formule(client, admin, processed_doc):
    r = client.put(
        f"/api/documents/{processed_doc}/fields",
        headers=admin,
        json={"fields": [{"name": "fournisseur", "value": '=HYPERLINK("http://evil","x")'}]},
    )
    assert r.status_code == 200, r.text
    client.post(f"/api/documents/{processed_doc}/validate", headers=admin)
    body = client.get("/api/export?format=csv&include_all=true", headers=admin).text.lstrip("﻿")
    rows = csv.DictReader(io.StringIO(body), delimiter=";")
    row = next(r for r in rows if r["Identifiant"] == str(processed_doc))
    assert row["Fournisseur / émetteur"].startswith("'=")


# ───────── Audit ─────────
def test_export_audit_cloisonne_et_verifiable(client, admin, other_tenant, processed_doc, tmp_path):
    r = client.get("/api/integrity/export", headers=other_tenant)
    assert r.status_code == 200
    data = r.json()
    with SessionLocal() as db:
        internal = _by_uuid(db, Document, processed_doc).id
    assert not any(
        e.get("action") == "document.upload" and e.get("entity_id") == internal for e in data["entries"]
    )  # le journal de l'autre tenant n'est pas divulgué
    path = tmp_path / "export.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    tool = Path(__file__).resolve().parents[2] / "tools" / "verify_audit_export.py"
    out = subprocess.run(
        [sys.executable, str(tool), str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert out.returncode == 0 and "INTÈGRE" in out.stdout, out.stdout + out.stderr
    assert client.get("/api/integrity/verify", headers=admin).json()["chain_breaks"] == []


def test_suppression_retire_le_fichier(client, admin):
    r = client.post(
        "/api/documents/upload",
        headers=admin,
        files=[("files", ("a_supprimer.png", _facture_png("FA-DEL"), "image/png"))],
    )
    doc_id = r.json()[0]["id"]
    for _ in range(240):
        if client.get(f"/api/documents/{doc_id}", headers=admin).json()["status"] not in ("uploaded", "processing"):
            break
        time.sleep(1)
    with SessionLocal() as db:
        stored = Path(_by_uuid(db, Document, doc_id).stored_path)
    assert stored.exists()
    assert client.delete(f"/api/documents/{doc_id}", headers=admin).status_code == 204
    assert not stored.exists()


def test_anomalie_resolue_avec_motif_puis_rouverte(client, admin, processed_doc):
    """Résolution tracée (qui, quand, motif), listée dans « Résolues », puis réouverture si insatisfaisante."""
    # Document propre au test, même numéro que processed_doc : doublon garanti, document encore « à valider »
    r = client.post(
        "/api/documents/upload",
        headers=admin,
        files=[("files", ("doublon.png", _facture_png("FA-2026-001"), "image/png"))],
    )
    doc_id = r.json()[0]["id"]
    for _ in range(240):
        doc = client.get(f"/api/documents/{doc_id}", headers=admin).json()
        if doc["status"] not in ("uploaded", "processing"):
            break
        time.sleep(1)
    open_anomalies = [a for a in doc["anomalies"] if not a["resolved"]]
    assert doc["status"] == "a_valider" and open_anomalies, doc
    processed_doc = doc_id
    a = open_anomalies[0]
    operateur = _login(client, "operateur@documind.mg", "Oper123!")
    assert client.post(f"/api/anomalies/{a['id']}/resolve", headers=operateur).status_code == 403

    r = client.post(f"/api/anomalies/{a['id']}/resolve", headers=admin, json={"note": "RIB confirmé par téléphone"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["resolved"] and body["resolution_note"] == "RIB confirmé par téléphone"
    assert body["resolved_by_name"] and body["resolved_at"]
    assert any(x["id"] == a["id"] for x in client.get("/api/anomalies?resolved=true", headers=admin).json())
    assert client.post(f"/api/anomalies/{a['id']}/resolve", headers=admin).status_code == 409

    r = client.post(f"/api/anomalies/{a['id']}/reopen", headers=admin, json={"reason": "Fournisseur injoignable"})
    assert r.status_code == 200 and not r.json()["resolved"] and r.json()["resolved_by_name"] is None
    events = client.get(f"/api/documents/{processed_doc}", headers=admin).json()["events"]
    motifs = {e["action"]: e["details"].get("motif") for e in events if e["action"].startswith("anomalie_")}
    assert motifs == {"anomalie_resolue": "RIB confirmé par téléphone", "anomalie_rouverte": "Fournisseur injoignable"}
