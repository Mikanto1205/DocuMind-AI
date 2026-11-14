"""Appels HTTP sortants vers des URL saisies par un utilisateur (webhooks) : protection SSRF (OWASP A10).

Refusé : schéma autre que http(s), identifiants dans l'URL, boucle locale, lien-local (métadonnées cloud
169.254.169.254), multicast, adresses réservées. Réseau privé : selon WEBHOOK_ALLOW_PRIVATE.
Les redirections ne sont jamais suivies (elles pourraient renvoyer vers une adresse interdite)."""

import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

from app.core.config import settings

BLOCKED_HOSTS = {"localhost", "metadata", "metadata.google.internal"}


class UnsafeUrl(ValueError):
    pass


def _ip_allowed(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return False
    return not (ip.is_private and not settings.WEBHOOK_ALLOW_PRIVATE)


def check_url(url: str, resolve: bool = True) -> str:
    """Retourne l'URL nettoyée ou lève UnsafeUrl."""
    url = (url or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeUrl("L'URL doit commencer par http:// ou https://")
    if settings.is_production and parts.scheme != "https":
        raise UnsafeUrl("En production, seules les URL https:// sont acceptées")
    if parts.username or parts.password:
        raise UnsafeUrl("L'URL ne doit pas contenir d'identifiants")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise UnsafeUrl("URL sans nom d'hôte")
    if host in BLOCKED_HOSTS or host.endswith(".localhost"):
        raise UnsafeUrl("Adresse interdite (boucle locale)")
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        if not resolve:
            return url
        try:
            infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
        except socket.gaierror:
            raise UnsafeUrl(f"Hôte introuvable : {host}") from None
        ips = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    if not ips or not all(_ip_allowed(ip) for ip in ips):
        raise UnsafeUrl("Adresse interdite (réseau interne, boucle locale ou métadonnées)")
    return url


def post_json(url: str, payload: dict, timeout: float = 20) -> httpx.Response:
    """POST JSON vers une URL vérifiée juste avant l'envoi (pas de redirection)."""
    check_url(url)
    r = httpx.post(url, json=payload, timeout=timeout, follow_redirects=False)
    r.raise_for_status()
    return r
