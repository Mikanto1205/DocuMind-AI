"""Relecture approfondie par le LLM (Groq), facultative et toujours soumise au garde-fou existant.

Par défaut les contrats ne partent pas (GROQ_ALLOWED_TYPES) : la relecture est alors refusée et tracée, l'analyse
locale reste complète. Si un administrateur autorise le type « contrat », le texte part masqué (IBAN, e-mails,
téléphones, noms) et chaque citation renvoyée est vérifiée mot pour mot dans le document : une clause ou un risque
que le texte ne contient pas est écarté. Aucune erreur technique (clé, réponse du fournisseur) n'est exposée."""

import json
import logging
import re

from app.features.contracts import text as tx
from app.features.extraction import llm, llm_guard
from app.features.extraction.llm_guard import LLMBlocked

log = logging.getLogger("documind.contracts.ai")
LEVELS = {"faible", "modere", "eleve"}
SYSTEM = (
    "Tu relis un contrat pour aider un juriste. Réponds uniquement en JSON : "
    '{"clauses": [{"type": "...", "citation": "..."}], "risques": [{"niveau": "faible|modere|eleve", '
    '"titre": "...", "explication": "...", "citation": "...", "recommandation": "..."}]}. '
    "Chaque « citation » doit être recopiée MOT POUR MOT depuis le texte fourni (30 à 250 caractères). "
    "N'invente aucune clause, date, signature ni montant : si le texte ne contient rien, renvoie des listes vides. "
    "Tu ne donnes pas d'avis sur la validité juridique du contrat."
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", tx.fold(s)).strip()


def verified(citation: str, text: str) -> int | None:
    """Position de la citation dans le texte (espaces et accents ignorés), ou None si elle n'y figure pas."""
    c = _norm(citation or "")
    if len(c) < 20:
        return None
    plain = _norm(text)
    pos = plain.find(c)
    if pos < 0:
        return None
    # position approximative dans le texte d'origine : proportion conservée (pour l'extrait et la page)
    return int(pos * len(text) / max(1, len(plain)))


def review(text: str, doc_type: str, document_id: int) -> dict:
    """{"used": bool, "reason": str | None, "clauses": [...], "risks": [...], "rejected": int}."""
    try:
        if reason := llm_guard.blocked_reason(text, stored_type=doc_type):
            llm_guard.refuse_document(reason, "analyse_contrat", document_id)
        masker = llm_guard.Masker()
        content = llm._chat(
            [
                {"role": "system", "content": SYSTEM + (llm_guard.MASK_RULE if masker.counts else "")},
                {"role": "user", "content": "TEXTE DU CONTRAT :\n" + masker.mask(llm._clip(text, 8000))},
            ],
            json_mode=True,
            temperature=0,
            purpose="analyse_contrat",
            document_id=document_id,
            masked=masker.counts,
        )
        data = masker.unmask(json.loads(content))
    except LLMBlocked as exc:
        return {"used": False, "reason": f"Relecture IA non effectuée : {exc}. L'analyse locale reste complète."}
    except (json.JSONDecodeError, ValueError, TypeError):
        log.warning("Relecture IA du contrat %s : réponse inexploitable", document_id)
        return {"used": False, "reason": "Réponse de l'IA inexploitable : seule l'analyse locale est affichée."}
    except Exception:  # panne réseau, quota, clé : détail dans les journaux serveur uniquement
        log.exception("Relecture IA du contrat %s impossible", document_id)
        return {"used": False, "reason": "Fournisseur IA indisponible : seule l'analyse locale est affichée."}

    clauses, risks, rejected = [], [], 0
    for c in data.get("clauses") or []:
        pos = verified(str(c.get("citation", "")), text) if isinstance(c, dict) else None
        if pos is None:
            rejected += 1
            continue
        clauses.append({"type": str(c.get("type", ""))[:60], "excerpt": str(c["citation"])[:300], "offset": pos})
    for r in data.get("risques") or []:
        pos = verified(str(r.get("citation", "")), text) if isinstance(r, dict) else None
        level = str(r.get("niveau", "")).lower() if isinstance(r, dict) else ""
        if pos is None or level not in LEVELS:
            rejected += 1
            continue
        risks.append(
            {
                "level": level,
                "title": str(r.get("titre", ""))[:120],
                "explanation": str(r.get("explication", ""))[:400],
                "excerpt": str(r["citation"])[:300],
                "recommendation": str(r.get("recommandation", ""))[:300],
                "offset": pos,
                "source": "ia",
            }
        )
    return {"used": True, "reason": None, "clauses": clauses, "risks": risks, "rejected": rejected}
