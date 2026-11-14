"""Traduction des erreurs de transmission : messages compréhensibles, détail technique conservé, secrets masqués."""

import httpx
import pytest

from app.core.outbound import UnsafeUrl
from app.features.integrations.errors import describe, scrub, technical


@pytest.mark.parametrize(
    "raw,code,statut",
    [
        ("[WinError 10061] Aucune connexion n’a pu être établie car l’ordinateur cible l’a expressément refusée",
         "connexion_refusee", "Connexion impossible"),
        ("ConnectError: [Errno 111] Connection refused", "connexion_refusee", "Connexion impossible"),
        ("ReadTimeout: timed out", "delai_depasse", "Délai de réponse dépassé"),
        ("HTTP 401 Unauthorized (POST)", "authentification", "Authentification refusée"),
        ("HTTP 403 Forbidden (POST)", "acces_refuse", "Accès refusé"),
        ("HTTP 404 Not Found (POST)", "service_introuvable", "Service introuvable"),
        ("HTTP 500 Internal Server Error (POST)", "erreur_destinataire", "Erreur du système destinataire"),
        ("HTTP 422 Unprocessable Entity (POST)", "transmission_rejetee", "Transmission rejetée"),
        ("ConnectError: [Errno 11001] getaddrinfo failed", "introuvable", "Système destinataire introuvable"),
        ("UnsafeUrl: Adresse interdite (boucle locale)", "adresse_refusee", "Adresse refusée"),
        ("OdooError: Authentification Odoo échouée.", "authentification", "Authentification refusée"),
        ("DolibarrError: Fournisseur introuvable : ACME", "donnees_refusees", "Transmission rejetée"),
        ("Échec webhook : destinataire injoignable", "injoignable", "Connexion impossible"),  # ancien format
        ("Erreur inattendue XYZ", "echec", "Échec de transmission"),
        (None, "echec", "Échec de transmission"),
    ],
)  # fmt: skip
def test_traduction(raw, code, statut):
    info = describe(raw)
    assert (info["code"], info["statut"]) == (code, statut)
    assert info["message"] and "Error" not in info["message"]  # aucun jargon technique dans l'explication


def test_detail_technique_d_une_reponse_http():
    request = httpx.Request("POST", "https://erp.exemple.mg/api?token=abc")
    exc = httpx.HTTPStatusError("x", request=request, response=httpx.Response(500, request=request))
    assert technical(exc) == "HTTP 500 Internal Server Error (POST)"  # sans l'URL ni son jeton


def test_detail_technique_d_une_exception():
    assert technical(httpx.ReadTimeout("timed out")) == "ReadTimeout: timed out"
    assert technical(UnsafeUrl("Adresse interdite (boucle locale)")) == "UnsafeUrl: Adresse interdite (boucle locale)"
    assert technical(httpx.ConnectTimeout("")) == "ConnectTimeout"


@pytest.mark.parametrize(
    "raw,secret",
    [
        ("ConnectError: https://admin:MotDePasse1@erp.exemple.mg/api", "MotDePasse1"),
        ("échec https://crm.exemple.mg/hook?api_key=XYZ123&x=1", "XYZ123"),
        ("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def refusé", "eyJhbGciOiJIUzI1NiJ9"),
        ("clé gsk_abcdefghijklmnop refusée", "gsk_abcdefghijklmnop"),
    ],
)
def test_aucun_secret_conserve(raw, secret):
    assert secret not in scrub(raw)
