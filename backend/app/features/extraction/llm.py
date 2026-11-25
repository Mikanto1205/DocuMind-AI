"""Extraction par le LLM Groq : prompts, appel, gestion des quotas, récupération des réponses tronquées,
exemples appris (few-shot) et assistant."""

import datetime as dt
import json
import logging
import re
import time

import httpx

from app.core.config import settings
from app.core.tenant_context import get_tenant
from app.features.extraction import ai_config
from app.features.extraction import aliases as alias_service
from app.features.extraction import llm_guard as guard
from app.features.extraction.classification import _guess_type, title_type

log = logging.getLogger("documind.llm")


SYSTEM_PROMPT = (
    "Tu es un moteur d'extraction de données pour documents d'entreprise (français, anglais, arabe). "
    "Tu réponds uniquement par un objet JSON valide, sans texte autour. "
    "Tu n'inventes jamais de valeur : si une information est absente, tu l'omets."
)

USER_PROMPT = """Analyse le texte OCR suivant et renvoie un JSON.

Exemple de réponse pour une facture :
{"doc_type": "facture", "doc_type_label": "Facture", "language": "fr",
 "champs_attendus": ["fournisseur", "numero_facture", "date_emission", "montant_ht", "tva", "montant_ttc"],
 "fields": {"fournisseur": {"value": "ACME Madagascar", "confidence": 0.9},
            "numero_facture": {"value": "FA-2025-001", "confidence": 0.9},
            "montant_ttc": {"value": "1344000", "confidence": 0.8},
            "adresse_fournisseur": {"value": "Lot II A 12 Antananarivo", "confidence": 0.8}}}

Exemple pour un document d'un autre type :
{"doc_type": "attestation_travail", "doc_type_label": "Attestation de travail", "language": "fr",
 "champs_attendus": ["employeur", "salarie", "poste", "date_embauche", "date", "signataire"],
 "fields": {"employeur": {"value": "Société X", "confidence": 0.9},
            "salarie": {"value": "Rakoto Jean", "confidence": 0.9}}}

TYPE ("doc_type") : un de ces types s'il correspond : facture, bon_commande, bon_livraison, contrat, cv, recu,
releve_bancaire, formulaire. Sinon, le vrai type du document en snake_case français (ex. ordre_virement,
attestation_travail, bulletin_paie, procuration, devis) : n'utilise "autre" que si le type est impossible à
déterminer. "doc_type_label" : l'intitulé lisible du type, tel qu'il apparaît sur le document si possible.
"champs_attendus" : les noms des champs qu'un document de ce type contient normalement, présents ou non ici.

CHAMPS ("fields") : extrais TOUTES les informations présentes dans le document (personnes, sociétés,
adresses, références, dates, montants, comptes, objet, motif, signataire…), une seule fois chacune,
avec un nom explicite en snake_case français. Pour tout document, même rédigé (cours, exercices, lettre,
rapport, article), donne au minimum : "titre", "auteur" ou "source", "date", "sujet" et "resume" (une phrase). Pour les types connus, utilise ces noms pour les informations correspondantes :
- facture : fournisseur, numero_facture, date_emission (AAAA-MM-JJ), echeance (AAAA-MM-JJ), montant_ht, tva, montant_ttc, devise, numero_commande, iban, quantite, prix_unitaire
- bon_commande : fournisseur, numero_commande, date (AAAA-MM-JJ), montant_ttc, quantite, prix_unitaire
- bon_livraison : fournisseur, numero_livraison, numero_commande, date (AAAA-MM-JJ), montant_ttc, quantite
- contrat : parties, objet, date_debut, date_fin, montant
- cv : nom, email, telephone, competences, formation, experience
- recu : commercant, date, montant_ttc
- releve_bancaire : banque, titulaire, iban, date_debut (AAAA-MM-JJ), date_fin (AAAA-MM-JJ), solde_initial, solde_final, total_debits, total_credits
- formulaire : intitule, numero_dossier, date (AAAA-MM-JJ), nom, email, telephone

Règles : copie les valeurs exactement comme dans le texte ; les montants sont des nombres sans
espace ni symbole ; "confidence" est ta certitude entre 0 et 1 ; omets tout champ absent du texte ;
"quantite" et "prix_unitaire" uniquement si le document ne contient qu'une seule ligne d'article.

RÈGLES SPÉCIFIQUES POUR LES CV :
- Le "nom" est TOUJOURS la première ligne en gros caractères (souvent en majuscules).
- L'"email" contient un @.
- Le "telephone" contient des chiffres (souvent avec +33, +261, etc.).
- La "formation" contient les mots Master, Licence, Diplôme, Université, École.
- L'"experience" contient les noms d'entreprises et les dates (ex: 05/2018 - 09/2023).

{{EXAMPLES}}TEXTE OCR :
<<<
{{TEXT}}
>>>"""

SAMPLE = (
    "FACTURE N° FA-2025-001\nFournisseur : ACME Madagascar\nDate : 10/10/2025\n"
    "Montant HT : 1 200 000 Ar\nTVA : 144 000 Ar\nMontant TTC : 1 344 000 Ar"
)


def _clip(text: str, limit: int) -> str:
    """Garde le début ET la fin : le solde final d'un relevé ou les signatures d'un contrat sont en bas de page."""
    if len(text) <= limit:
        return text
    head = int(limit * 0.65)
    return text[:head] + "\n[…]\n" + text[-(limit - head) :]


RETRIES = 6  # extraction en arrière-plan : mieux vaut attendre le quota que perdre l'IA sur un lot de documents
ASK_RETRIES = 2  # assistant : une personne attend la réponse
MAX_WAIT = 60  # secondes : au-delà (quota journalier épuisé), inutile d'attendre, le pipeline passe aux heuristiques
DEFAULT_WAIT = 2


def _post_groq(payload: dict, retries: int = RETRIES) -> httpx.Response:
    """Appel à Groq ; un dépassement de quota par minute (429) ou une panne passagère (5xx) sont réessayés."""
    url = f"{settings.GROQ_BASE_URL.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.GROQ_API_KEY}"}
    for attempt in range(1, retries + 1):
        r = httpx.post(url, headers=headers, json=payload, timeout=settings.GROQ_TIMEOUT)
        if r.status_code != 429 and r.status_code < 500:
            return r
        try:
            wait = float(r.headers.get("retry-after", DEFAULT_WAIT))
        except ValueError:
            wait = DEFAULT_WAIT
        if attempt == retries or wait > MAX_WAIT:
            break
        log.warning("Groq HTTP %s : nouvel essai dans %.0f s (%s/%s)", r.status_code, wait, attempt, retries)
        time.sleep(wait)
    if r.status_code == 429:
        raise RuntimeError(f"Quota Groq atteint : nouvel essai possible dans {r.headers.get('retry-after', '?')} s")
    raise RuntimeError(f"Groq indisponible (HTTP {r.status_code})")


def _require_key() -> None:
    if not settings.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY manquante dans backend/.env")


def _chat(
    messages: list[dict],
    json_mode: bool,
    temperature: float,
    model: str | None = None,
    retries: int = RETRIES,
    purpose: str = "extraction",
    document_id: int | None = None,
    masked: dict[str, int] | None = None,
) -> str:
    """Seul point d'envoi vers Groq : aucun appel ne part sans l'autorisation tracée de guard.authorize."""
    _require_key()
    payload: dict = {
        "model": model or ai_config.active_model(),
        "temperature": temperature,
        "max_completion_tokens": settings.GROQ_MAX_TOKENS,
        "messages": messages,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    content = "\n".join(m["content"] for m in messages)
    guard.authorize(purpose, document_id, content, payload["model"], masked or {})
    r = _post_groq(payload, retries)
    if r.status_code >= 400:
        error = r.json().get("error", {}) if "json" in r.headers.get("content-type", "") else {}
        # JSON invalide produit par le modèle : Groq renvoie le texte généré, _salvage en garde les champs complets
        if error.get("code") == "json_validate_failed" and error.get("failed_generation"):
            log.warning("Réponse JSON invalide du modèle : tentative de récupération")
            return error["failed_generation"]
        raise RuntimeError(f"Groq HTTP {r.status_code} : {str(error.get('message', ''))[:200]}")
    data = r.json()
    usage = data.get("usage") or {}
    log.info(
        "Groq : prompt %s jetons, réponse %s jetons en %.1fs",
        usage.get("prompt_tokens"),
        usage.get("completion_tokens"),
        usage.get("total_time") or 0,
    )
    return data["choices"][0]["message"].get("content") or ""


def check_groq() -> dict:
    """État de la connexion et du modèle configuré, pour la page Paramètres. Ne renvoie jamais la clé."""
    if not settings.GROQ_API_KEY:
        return {"ok": False, "error": "GROQ_API_KEY manquante dans backend/.env"}
    try:
        r = httpx.get(
            f"{settings.GROQ_BASE_URL.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
            timeout=5,
        )
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"Groq injoignable : {exc.__class__.__name__}"}
    if r.status_code in (401, 403):
        return {"ok": False, "error": "Clé GROQ_API_KEY refusée par Groq"}
    if r.status_code >= 400:
        return {"ok": False, "error": f"Groq indisponible (HTTP {r.status_code})"}
    models = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
    return {
        "ok": True,
        "configured_model": ai_config.active_model(),
        "env_model": settings.GROQ_MODEL,
        "model_available": ai_config.active_model() in models,
        "mode": guard.effective_mode(),
        "allowed_types": sorted(guard.allowed_types()),
        "mask_names": settings.GROQ_MASK_NAMES,
    }


def _examples(text: str, cutoff: dt.datetime | None = None, exclude_id: int | None = None) -> str:
    """Exemples validés par des humains (apprentissage par les corrections). Jamais bloquant."""
    tid = get_tenant()
    if settings.FEWSHOT_EXAMPLES <= 0 or tid is None:
        return ""
    try:
        from app.core.database import SessionLocal
        from app.features.extraction.fewshot import build

        with SessionLocal() as db:
            return build(db, tid, _guess_type(text), text, settings.FEWSHOT_EXAMPLES, cutoff, exclude_id)
    except Exception:
        return ""


_FIELD = re.compile(
    r'"([\w\-]+)"\s*:\s*\{\s*"value"\s*:\s*("(?:[^"\\]|\\.)*"|null|-?\d+(?:\.\d+)?)'
    r'\s*,\s*"confidence"\s*:\s*(\d+(?:\.\d+)?)\s*\}'
)
_NUMBERED = re.compile(r"_\d+$")  # prix_unitaire_29, _30… : signature d'une génération qui boucle


def _salvage(content: str) -> dict:
    """Réponse coupée ou JSON invalide : on garde les champs complets du début, sans la répétition numérotée.
    Lève ValueError si rien n'est exploitable (le pipeline passe alors à l'extraction heuristique)."""
    fields: dict = {}
    for name, raw, conf in _FIELD.findall(content):
        if name not in fields and not _NUMBERED.search(name):
            fields[name] = {"value": json.loads(raw), "confidence": float(conf)}
    if not fields:
        raise ValueError("Réponse JSON inexploitable")
    head = {
        k: m.group(1)
        for k in ("doc_type", "doc_type_label", "language")
        if (m := re.search(rf'"{k}"\s*:\s*"([^"]*)"', content))
    }
    if m := re.search(r'"champs_attendus"\s*:\s*\[([^\]]*)\]', content):
        head["champs_attendus"] = re.findall(r'"([^"]+)"', m.group(1))
    return {**head, "fields": fields}


def _squash(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def _drop_prompt_copies(fields: dict, instructions: str, text: str) -> None:
    """Le modèle recopie parfois ses consignes ou les exemples (« TOUJOURS la première ligne… ») :
    une valeur présente dans le prompt mais absente du document est retirée, quelle que soit sa longueur."""
    prompt, doc = _squash(instructions), _squash(text)
    for name in list(fields):
        item = fields[name]
        value = _squash(str(item.get("value") if isinstance(item, dict) else item or ""))
        if len(value) >= 6 and value in prompt and value not in doc:
            del fields[name]


def extract_with_llm(
    text: str,
    use_examples: bool = True,
    model: str | None = None,
    cutoff: dt.datetime | None = None,
    exclude_id: int | None = None,
    document_id: int | None = None,
) -> dict:
    _require_key()
    if reason := guard.blocked_reason(text):
        guard.refuse_document(reason, "extraction", document_id)
    examples = _examples(text, cutoff, exclude_id) if use_examples else ""
    if title := title_type(text):  # le titre guide le modèle (sinon il prend tout pour une facture)
        examples += f'TITRE DU DOCUMENT : « {title[1] or title[0]} » → "doc_type": "{title[0]}".\n\n'
    clipped = _clip(text, 6000 if examples else 8000)
    # Les exemples appris contiennent les valeurs d'autres documents : ils sont masqués comme le document
    masker = guard.Masker()
    prompt = USER_PROMPT.replace("{{EXAMPLES}}", masker.mask(examples)).replace("{{TEXT}}", masker.mask(clipped))
    content = _chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT + (guard.MASK_RULE if masker.counts else "")},
            {"role": "user", "content": prompt},
        ],
        json_mode=True,
        temperature=0,
        model=model,
        document_id=document_id,
        masked=masker.counts,
    )
    try:
        result = json.loads(content)
    except json.JSONDecodeError:
        result = _salvage(content)
        log.warning("Réponse JSON coupée (génération en boucle) : %s champ(s) récupéré(s)", len(result["fields"]))
    result = masker.unmask(result)
    if isinstance(result, dict) and isinstance(result.get("fields"), dict):
        instructions = USER_PROMPT.replace("{{EXAMPLES}}", examples).split("TEXTE OCR")[0]
        _drop_prompt_copies(result["fields"], SYSTEM_PROMPT + instructions, text)
        # règles de mapping : noms de champs variants → noms standards
        result["fields"] = alias_service.apply(str(result.get("doc_type", "")).strip().lower(), result["fields"])
    return result


ASK_MODES = {
    "court": "en trois phrases au maximum",
    "detail": "de façon complète mais concise (huit phrases au maximum), en indiquant la page quand elle est donnée "
    "(« [#1, p. 2] »)",
    "resume": "sous forme de résumé structuré : une phrase d'introduction puis les points clés en liste à puces "
    "(dix au plus), sans rien ajouter qui ne figure dans le texte fourni",
    "comparaison": "en commentant le TABLEAU fourni (déjà calculé par le système) : différences importantes et "
    "points communs, sans recalculer ni recopier tout le tableau, six phrases au maximum",
}


def ask_llm(question: str, facts: str, context: str, history: list[dict] | None = None, mode: str = "court") -> str:
    """`history` : derniers échanges de la conversation ({"role": "user"|"ai", "text"}), masqués comme le reste.
    `mode` : forme de la réponse (court, detail, resume, comparaison) ; les règles de fond ne changent pas."""
    _require_key()
    masker = guard.Masker()
    question, facts, context = masker.mask(question), masker.mask(facts), masker.mask(context)
    previous = "\n".join(
        f"{'Utilisateur' if t['role'] == 'user' else 'Assistant'} : {masker.mask(t['text'])}" for t in (history or [])
    )
    system = (
        f"Tu es l'assistant documentaire de DocuMind AI. Réponds en français, {ASK_MODES.get(mode, ASK_MODES['court'])}, "
        "uniquement avec les informations fournies. Si elles manquent, réponds : "
        "« Je ne trouve pas cette information dans les documents. » "
        "Cite les documents sous la forme [#id]. N'effectue aucun calcul : n'additionne, ne soustrais et ne "
        "compte jamais toi-même ; un total ou un nombre ne peut venir que des FAITS CALCULÉS. Sans fait calculé, "
        "donne les valeurs document par document. Tu peux utiliser des listes à puces ou un tableau Markdown."
        + (guard.MASK_RULE if masker.counts else "")
    )
    user = f"FAITS CALCULÉS :\n{facts or 'aucun'}\n\nDOCUMENTS :\n{context or 'aucun'}\n\n"
    if previous:  # la question peut y faire référence (« et le mois dernier ? ») ; les faits restent la seule base
        user += f"ÉCHANGES PRÉCÉDENTS :\n{previous}\n\n"
    user += f"QUESTION : {question}"
    answer = _chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        json_mode=False,
        temperature=0.1,
        retries=ASK_RETRIES,
        purpose="assistant",
        masked=masker.counts,
    )
    return masker.unmask(answer).strip()


def quick_test() -> dict:
    t0 = time.time()
    result = extract_with_llm(SAMPLE, use_examples=False)
    return {"seconds": round(time.time() - t0, 1), "result": result}
