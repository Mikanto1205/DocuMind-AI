"""Connexion d'une intégration à son système cible.

- Odoo : adresse, base de données, identifiant et mot de passe (ou clé API) ;
- Dolibarr : adresse et clé API (DOLAPIKEY) ;
- JSON (ERP, CRM, webhook) : adresse de réception (Integration.url).
Le secret est chiffré en base (Fernet) et n'est jamais renvoyé. Sans configuration propre, Odoo et Dolibarr
reprennent les variables d'environnement du serveur (ODOO_*, DOLIBARR_*), comme avant.
Adresses : garde SSRF commune ; un ERP local (http://localhost:8069…) n'est accepté qu'hors production,
ou si ERP_ALLOW_LOCAL est activé."""

import ipaddress
import time
from urllib.parse import urlsplit

from app.core.config import settings
from app.core.outbound import UnsafeUrl
from app.core.outbound import check_url as outbound_check
from app.features.integrations.models import Integration

FIELDS = {"odoo": ("url", "database", "login", "secret"), "dolibarr": ("url", "secret")}


def _allow_local() -> bool:
    flag = getattr(settings, "ERP_ALLOW_LOCAL", None)
    return flag if flag is not None else not settings.is_production


def _is_local(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if _is_local(url):
        if not _allow_local():
            raise UnsafeUrl("Adresse locale refusée en production (ERP_ALLOW_LOCAL désactivé)")
        if urlsplit(url).scheme not in ("http", "https"):
            raise UnsafeUrl("L'URL doit commencer par http:// ou https://")
        return url
    return outbound_check(url).rstrip("/")


def _decrypt(value: str | None) -> str:
    if not value:
        return ""
    from app.core.storage import decrypt

    return decrypt(value.encode()).decode()


def encrypt(value: str) -> str:
    from app.core.storage import encrypt as enc

    return enc(value.encode()).decode()


def params(integ: Integration) -> dict:
    """Paramètres de connexion effectifs (secret déchiffré), propres à l'intégration ou repris du serveur."""
    cfg = integ.config or {}
    if integ.kind == "odoo":
        if cfg.get("url"):
            return {"url": cfg["url"], "database": cfg.get("database", ""), "login": cfg.get("login", ""),
                    "secret": _decrypt(integ.secret_enc), "source": "integration"}  # fmt: skip
        return {"url": settings.ODOO_URL, "database": settings.ODOO_DB, "login": settings.ODOO_USER,
                "secret": settings.ODOO_PASSWORD, "source": "serveur"}  # fmt: skip
    if integ.kind == "dolibarr":
        if cfg.get("url"):
            return {"url": cfg["url"], "secret": _decrypt(integ.secret_enc), "source": "integration"}
        return {"url": settings.DOLIBARR_URL, "secret": settings.DOLIBARR_API_KEY, "source": "serveur"}
    return {"url": integ.url or "", "source": "integration"}


def missing(integ: Integration) -> list[str]:
    p = params(integ)
    need = FIELDS.get(integ.kind, ("url",))
    return [f for f in need if not p.get(f)]


def public(integ: Integration) -> dict:
    """Vue de la connexion sans secret."""
    p = params(integ)
    return {
        "url": p.get("url") or None,
        "database": p.get("database") or None,
        "login": p.get("login") or None,
        "has_secret": bool(p.get("secret")),
        "source": p["source"],
        "missing": missing(integ),
        "last_test_at": integ.last_test_at.isoformat() if integ.last_test_at else None,
        "last_test_ok": integ.last_test_ok,
        "last_test_error": integ.last_test_error,
    }


def test(integ: Integration) -> dict:
    """Test réel de connexion (Odoo : authentification XML-RPC ; Dolibarr : /status avec la clé API).
    Pour un envoi JSON, aucune donnée n'est postée : seule l'adresse est contrôlée."""
    from app.features.integrations import dolibarr, odoo

    lacking = missing(integ)
    if lacking:
        return {"ok": False, "tested": False, "message": "Configuration incomplète : " + ", ".join(lacking)}
    p = params(integ)
    start = time.monotonic()
    try:
        check_url(p["url"])
        if integ.kind == "odoo":
            version = odoo.check(p)
            message = f"Connexion Odoo réussie{f' (version {version})' if version else ''}."
        elif integ.kind == "dolibarr":
            version = dolibarr.check(p)
            message = f"Connexion Dolibarr réussie{f' (version {version})' if version else ''}."
        else:
            return {"ok": True, "tested": False,
                    "message": "Adresse valide. Aucun envoi de test n'est fait vers un webhook : utilisez "
                               "« Tester la transformation » puis un envoi réel."}  # fmt: skip
    except (UnsafeUrl, odoo.OdooError, dolibarr.DolibarrError) as exc:
        return {"ok": False, "tested": True, "message": str(exc)}
    return {"ok": True, "tested": True, "message": message, "latency_ms": round((time.monotonic() - start) * 1000)}
