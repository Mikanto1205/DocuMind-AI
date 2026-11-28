"""Tests des correctifs de sécurité (OWASP Top 10 / ISO 27001) : aucun accès réseau ni base requis."""

import datetime as dt
import hashlib
import json

import jwt
import pytest

from app.core import outbound
from app.core import storage as storage_service
from app.core.config import settings
from app.core.security import (
    LoginThrottle,
    check_password_policy,
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.features.audit import seal as audit_seal
from app.features.extraction.classification import _guess_type
from app.features.extraction.pipeline import field_name
from app.features.ingestion.service import IngestError, validate
from app.features.insights.cashflow import _add_months
from app.features.integrations.dolibarr import _filter_value
from app.features.integrations.export import spreadsheet_safe
from app.features.rules.schemas import RuleIn, check_rule_regex
from app.features.users.schemas import UserCreate

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# ───────── A07 : authentification ─────────
@pytest.mark.parametrize("pwd", ["", "toutminuscule123", "SANSCHIFFRESNISYMBOLE", "a" * 80 + "A1!"])
def test_politique_mot_de_passe_refuse(pwd):
    with pytest.raises(ValueError):
        check_password_policy(pwd)


def test_politique_mot_de_passe_accepte():
    check_password_policy("Documind-2026!")
    check_password_policy("aB1")  # aucune longueur minimale imposée
    with pytest.raises(ValueError):
        UserCreate(email="a@b.mg", full_name="Test", password="faible")


def test_verify_password_sans_hache_est_faux():
    assert verify_password("x", None) is False
    h = hash_password("Documind-2026!")
    assert verify_password("Documind-2026!", h) and not verify_password("autre", h)


def test_jeton_altere_ou_incomplet_refuse():
    token = create_access_token("1", "admin", 2)
    assert decode_token(token)["tenant"] == 2
    with pytest.raises(jwt.PyJWTError):
        decode_token(token[:-2] + ("A" if token[-2] != "A" else "B") + token[-1])
    sans_iat = jwt.encode(
        {"sub": "1", "exp": dt.datetime.now(dt.UTC) + dt.timedelta(minutes=5)}, settings.SECRET_KEY, algorithm="HS256"
    )
    with pytest.raises(jwt.PyJWTError):
        decode_token(sans_iat)
    with pytest.raises(jwt.PyJWTError):  # algorithme « none » refusé
        decode_token(jwt.encode({"sub": "1", "iat": 0, "exp": 9999999999}, None, algorithm="none"))


def test_verrouillage_apres_echecs():
    t = LoginThrottle()
    for _ in range(settings.LOGIN_MAX_ATTEMPTS - 1):
        t.failure("user:x")
    assert t.retry_after("user:x", settings.LOGIN_MAX_ATTEMPTS) == 0
    t.failure("user:x")
    assert t.retry_after("user:x", settings.LOGIN_MAX_ATTEMPTS) > 0
    t.success("user:x")
    assert t.retry_after("user:x", settings.LOGIN_MAX_ATTEMPTS) == 0


# ───────── A10 : SSRF ─────────
@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/x",
        "http://127.0.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "ftp://exemple.com/",
        "file:///etc/passwd",
        "http://user:pwd@exemple.com/",
        "http://0.0.0.0/",
        "http://api.localhost/",
    ],
)
def test_url_interdite(url):
    with pytest.raises(outbound.UnsafeUrl):
        outbound.check_url(url)


def test_reseau_prive_selon_configuration(monkeypatch):
    monkeypatch.setattr(settings, "WEBHOOK_ALLOW_PRIVATE", True)
    assert outbound.check_url("http://10.0.0.5/hook")
    monkeypatch.setattr(settings, "WEBHOOK_ALLOW_PRIVATE", False)
    with pytest.raises(outbound.UnsafeUrl):
        outbound.check_url("http://10.0.0.5/hook")
    assert outbound.check_url("https://93.184.215.14/hook")


def test_https_obligatoire_en_production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with pytest.raises(outbound.UnsafeUrl):
        outbound.check_url("http://93.184.215.14/hook")


# ───────── A03 : injections ─────────
def test_injection_formule_tableur():
    assert spreadsheet_safe('=HYPERLINK("http://x")') == '\'=HYPERLINK("http://x")'
    assert spreadsheet_safe("+33 1 23") == "'+33 1 23"
    assert spreadsheet_safe("ACME") == "ACME" and spreadsheet_safe(1200) == 1200


def test_filtre_dolibarr_neutralise():
    assert "'" not in _filter_value("ACME') or (t.rowid:>:0") and "(" not in _filter_value("a(b)")


@pytest.mark.parametrize("rx", ["(a+)+$", "(\\w*)*x", "([a-z]+){2,}", "(", "a" * 300])
def test_regex_de_regle_refusee(rx):
    with pytest.raises(ValueError):
        check_rule_regex(rx)


def test_regex_de_regle_acceptee():
    rule = RuleIn(name="Format", field="numero_facture", operator="regex", value=r"FA-\d{4}-\d+")
    assert rule.value


# ───────── Dépôt de fichiers ─────────
def test_contenu_doit_correspondre_a_l_extension():
    assert validate("f.png", PNG)[2] == "image/png"
    with pytest.raises(IngestError):
        validate("f.png", b"%PDF-1.7 ...")
    with pytest.raises(IngestError):
        validate("f.pdf", PNG)
    with pytest.raises(IngestError) as e:
        validate("virus.exe", b"MZ")
    assert e.value.status == 415
    assert validate("../../etc/f.png", PNG)[0] == "f.png"  # pas de traversée de répertoire


# ───────── A02 : chiffrement au repos ─────────
def test_chiffrement_fichiers(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "S3_ENABLED", False)
    ref = storage_service.save_file(b"secret", ".png")
    with open(ref, "rb") as fh:
        assert b"secret" not in fh.read()
    assert storage_service.read_file(ref) == b"secret"
    storage_service.delete_file(ref)
    assert not list(tmp_path.iterdir())
    assert storage_service.decrypt(b"ancien fichier en clair") == b"ancien fichier en clair"


def test_s3_indisponible_bascule_sur_disque(tmp_path, monkeypatch):
    from app.core import s3 as s3_service

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "S3_ENABLED", True)
    monkeypatch.setattr(s3_service, "_get_client", lambda: None)
    ref = storage_service.save_file(b"x", ".pdf")  # avant : récursion infinie
    assert storage_service.read_file(ref) == b"x"


# ───────── Intégrité de l'audit multi-tenant ─────────
class _E:
    def __init__(self, id, tenant_id, prev_hash, hash):
        self.id, self.tenant_id, self.prev_hash, self.hash = id, tenant_id, prev_hash, hash
        self.user_id, self.action, self.entity, self.entity_id, self.details, self.ts = None, "a", "e", None, {}, "t"


def test_chaine_par_tenant_sans_faux_positif():
    entries = [_E(1, 1, "G", "a1"), _E(2, 2, "G", "b1"), _E(3, 1, "a1", "a2"), _E(4, 2, "b1", "b2")]
    assert audit_seal.chain_breaks(entries) == []
    entries[3].prev_hash = "faux"
    assert audit_seal.chain_breaks(entries) == [4]


def test_export_masque_les_autres_tenants_et_reste_verifiable(tmp_path):
    entries = [_E(1, 1, "G", "a1"), _E(2, 2, "G", "b1"), _E(3, 1, "a1", "a2")]
    out = audit_seal.export_entries(entries, tenant_id=1)
    assert out[1] == {"id": 2, "leaf": audit_seal.leaf(audit_seal.entry_dict(entries[1])).hex()}
    import tools.verify_audit_export as tool

    assert tool.root([tool.leaf(e) for e in out]) == audit_seal.root(
        [audit_seal.leaf(audit_seal.entry_dict(e)) for e in entries]
    )


# ───────── Corrections fonctionnelles ─────────
def test_classification_mots_entiers():
    texte = "FACTURE N° FA-1\nPour toute information, contactez-nous\nMontant TTC : 100"
    assert _guess_type(texte) == "facture"  # « information » contenait « formation » → CV
    assert _guess_type("CURRICULUM VITAE\nJean Rakoto") == "cv"


def test_nom_de_champ_normalise():
    assert field_name("Numéro de Facture") == "numero_de_facture"
    assert len(field_name("x" * 200)) == 60


def test_mois_suivants():
    assert _add_months(dt.date(2026, 11, 1), 1) == dt.date(2026, 12, 1)
    assert _add_months(dt.date(2026, 11, 1), 3) == dt.date(2027, 2, 1)


def test_modele_fraude_altere_refuse(tmp_path, monkeypatch):
    from app.features.anomalies import fraud_ml as f

    monkeypatch.setattr(settings, "FRAUD_ML_MODEL_PATH", str(tmp_path / "m.joblib"))
    path = f.model_path(7)
    path.write_bytes(b"pickle malveillant")
    path.with_suffix(".joblib.sig").write_text(hashlib.sha256(b"autre").hexdigest())
    with pytest.raises(ValueError):
        f._load(path)
    assert json.dumps({"ok": True})
