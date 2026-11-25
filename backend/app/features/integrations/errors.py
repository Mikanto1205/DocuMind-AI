"""Erreurs de transmission vers un système cible (ERP, CRM, webhook) : détail technique conservé pour le
diagnostic, et traduction unique en message compréhensible pour l'interface.

- `technical(exc)` : texte technique à enregistrer (type d'exception + message, sans secret) ;
- `describe(raw)` : {code, statut, message} pour l'utilisateur, calculé à l'affichage, donc valable aussi pour
  les envois enregistrés avant cette traduction."""

import re

import httpx

MAX_LENGTH = 500
GENERIC = (
    "echec",
    "Échec de transmission",
    "La transmission a échoué pour une raison non identifiée. Contactez votre administrateur si le problème persiste.",
)

# (code, statut court, explication, motif reconnu dans le détail technique) : du plus précis au plus général
RULES: list[tuple[str, str, str, re.Pattern]] = [
    (
        "adresse_refusee",
        "Adresse refusée",
        "La sécurité de DocuMind refuse l'adresse configurée (réseau interne, adresse locale ou format "
        "invalide). Vérifiez l'adresse du système destinataire.",
        re.compile(r"UnsafeUrl|Adresse interdite|L'URL |URL sans nom|seules les URL https", re.I),
    ),
    (
        "introuvable",
        "Système destinataire introuvable",
        "Impossible de localiser le système destinataire. Vérifiez son adresse.",
        re.compile(
            r"getaddrinfo|1100[12]|name or service not known|nodename nor servname|name resolution"
            r"|H[ôo]te introuvable",
            re.I,
        ),
    ),  # fmt: skip
    (
        "delai_depasse",
        "Délai de réponse dépassé",
        "Le système destinataire n'a pas répondu dans le délai prévu. Réessayez plus tard.",
        re.compile(r"timeout|timed out|10060|d[ée]lai", re.I),
    ),
    (
        "connexion_refusee",
        "Connexion impossible",
        "Le système destinataire refuse la connexion ou n'est pas démarré. Vérifiez sa disponibilité.",
        re.compile(r"10061|connection refused|econnrefused|express[ée]ment refus[ée]e", re.I),
    ),
    (
        "certificat",
        "Connexion sécurisée refusée",
        "Le certificat de sécurité du système destinataire n'est pas valide. Vérifiez sa configuration HTTPS.",
        re.compile(r"\bSSL\b|certificate|certificat", re.I),
    ),
    (
        "injoignable",
        "Connexion impossible",
        "Le système destinataire est injoignable. Vérifiez sa disponibilité et la connexion réseau.",
        re.compile(r"ConnectError|1005[01]|1006[45]|network is unreachable|injoignable|unreachable", re.I),
    ),
    (
        "authentification",
        "Authentification refusée",
        "Authentification refusée. Vérifiez les identifiants de connexion au système destinataire.",
        re.compile(r"Authentification .*[ée]chou[ée]e|Unauthorized|invalid credentials", re.I),
    ),
    (
        "configuration",
        "Configuration incomplète",
        "La connexion au système destinataire n'est pas entièrement configurée.",
        re.compile(r"Configuration .*incompl[èe]te|non configur[ée]e", re.I),
    ),
    (
        "donnees_refusees",
        "Transmission rejetée",
        "Le système destinataire ne connaît pas le fournisseur de ce document. Créez-le ou corrigez le champ "
        "fournisseur.",
        re.compile(r"Fournisseur (introuvable|absent)", re.I),
    ),
    (
        "donnees_invalides",
        "Données à compléter",
        "Le document ne respecte pas le mapping : un champ obligatoire est absent ou une valeur n'est pas au bon "
        "format. Corrigez le document ou la correspondance, puis renvoyez-le.",
        re.compile(r"Donn[ée]es invalides|Aucun mapping", re.I),
    ),
    (
        "referentiel",
        "Transmission rejetée",
        "Une valeur du document n'existe pas dans le système destinataire (devise, taxe…). Créez-la dans l'ERP "
        "ou corrigez le document.",
        re.compile(r"Devise introuvable|Taxe introuvable", re.I),
    ),
]

HTTP = {
    401: ("authentification", "Authentification refusée", RULES[6][2]),
    403: ("acces_refuse", "Accès refusé", "Accès refusé. Vérifiez les autorisations configurées."),
    404: ("service_introuvable", "Service introuvable", "Service ou ressource introuvable. Vérifiez l'adresse."),
    408: ("delai_depasse", RULES[2][1], RULES[2][2]),
    413: ("donnees_refusees", "Transmission rejetée", "Le document envoyé dépasse la taille acceptée."),
    429: ("trop_de_demandes", "Trop de demandes", "Le système destinataire limite les envois. Réessayez plus tard."),
}
HTTP_CODE = re.compile(r"HTTP\s*(\d{3})|error '(\d{3})|status(?:_code)?[ =:]+(\d{3})", re.I)

# Secrets possibles dans un message d'exception : identifiants dans une URL, paramètres sensibles, jetons
SECRETS = [
    (re.compile(r"(://)[^/\s:@]+:[^/\s@]+@"), r"\1***@"),
    (re.compile(r"([?&](?:[\w-]*(?:token|key|secret|password|passwd|pwd|auth|signature)[\w-]*)=)[^&\s'\"]+", re.I),
     r"\1***"),
    (re.compile(r"(Bearer|Basic|Token)\s+[\w.~+/=-]+", re.I), r"\1 ***"),
    (re.compile(r"\b(?:gsk|sk|pk|ghp|xox[bp])[_-][\w-]{8,}"), "***"),
]  # fmt: skip


def scrub(text: str) -> str:
    for pattern, repl in SECRETS:
        text = pattern.sub(repl, text)
    return text[:MAX_LENGTH]


def technical(exc: Exception) -> str:
    """Détail technique d'une exception de transmission, sans secret, pour l'historique et les journaux."""
    if isinstance(exc, httpx.HTTPStatusError):
        response = exc.response
        return scrub(f"HTTP {response.status_code} {response.reason_phrase} ({exc.request.method})")
    message = str(exc).strip()
    return scrub(f"{type(exc).__name__}: {message}" if message else type(exc).__name__)


def describe(raw: str | None) -> dict:
    """Message compréhensible pour un détail technique enregistré ; message générique si inconnu."""
    text = raw or ""
    if m := HTTP_CODE.search(text):
        code = int(next(g for g in m.groups() if g))
        if code in HTTP:
            key, statut, message = HTTP[code]
        elif code >= 500:
            key, statut, message = (
                "erreur_destinataire",
                "Erreur du système destinataire",
                "Le système destinataire a rencontré une erreur interne. Réessayez plus tard ou contactez "
                "son administrateur.",
            )
        else:
            key, statut, message = (
                "transmission_rejetee",
                "Transmission rejetée",
                "Le système destinataire a refusé les données envoyées. Vérifiez la correspondance des champs.",
            )
        return {"code": key, "statut": statut, "message": message}
    for key, statut, message, pattern in RULES:
        if pattern.search(text):
            return {"code": key, "statut": statut, "message": message}
    return dict(zip(("code", "statut", "message"), GENERIC, strict=True))
