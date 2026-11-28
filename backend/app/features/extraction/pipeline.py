import bisect
import logging
import re
import time
import unicodedata

from app.core.config import settings
from app.core.database import SessionLocal
from app.features.anomalies.service import refresh_anomalies
from app.features.audit import service as audit_service
from app.features.documents.models import Document, ExtractionField, ValidationEvent
from app.features.extraction import ai_config
from app.features.extraction import aliases as alias_service
from app.features.extraction.classification import field_name, has_type_evidence
from app.features.extraction.doctypes import EXTRA_TYPES
from app.features.extraction.heuristics import FR_MONTHS, heuristic_extract
from app.features.extraction.llm import extract_with_llm
from app.features.extraction.llm_guard import LLMBlocked
from app.features.extraction.ocr import extract_text
from app.features.rules.service import REQUIRED, parse_date, to_number

log = logging.getLogger("documind")
DOC_TYPES = {"facture", "contrat", "cv", "bon_commande", "bon_livraison", "recu", "autre"} | set(EXTRA_TYPES)
TYPE_ALIASES = {
    "bon_de_commande": "bon_commande",
    "purchase_order": "bon_commande",
    "bon_de_livraison": "bon_livraison",
    "delivery_note": "bon_livraison",
    "releve_de_compte": "releve_bancaire",
    "releve": "releve_bancaire",
    "bank_statement": "releve_bancaire",
    "account_statement": "releve_bancaire",
    "invoice": "facture",
    "contract": "contrat",
    "receipt": "recu",
    "form": "formulaire",
    "resume": "cv",
}
PLACEHOLDERS = {"nom_du_champ", "nom_champ", "champ", "field", "field_name", "nom", "exemple", "name"}
GENERIC_TYPES = {
    "autre",
    "autres",
    "inconnu",
    "unknown",
    "other",
    "document",
    "divers",
    "type",
    "doc_type",
    "snake_case",
}
MAX_FIELDS = 40  # toutes les informations du document, sans laisser une génération qui boucle tout remplir
MAX_EXPECTED = 15
SHORT_VALUE = 40  # en dessous, une valeur absente du texte OCR est écartée (non affichée)
BLANK_FORM_PCT = 60  # part de champs vides à partir de laquelle un formulaire est considéré comme non rempli
FORM_CHARS_PER_FIELD = 400  # au-delà de ce texte par libellé, c'est un document rédigé, pas un formulaire
NAME_TYPES = {"cv", "formulaire"}
# Champs propres à un type : le modèle remplit parfois la liste d'un autre type du prompt
# (solde_initial = « 0 » sur une facture) ; sur un autre type connu, ils sont écartés
TYPE_ONLY = {
    "releve_bancaire": {"titulaire", "solde_initial", "solde_final", "total_debits", "total_credits"},
    "cv": {"competences", "formation", "experience"},
}
ARABIC = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]"
)  # blocs arabes + formes de pr\u00E9sentation


def normalize_type(v) -> str:
    s = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode().lower().strip()
    s = re.sub(r"[^a-z]+", "_", s).strip("_")[:60]
    return TYPE_ALIASES.get(s, s)


def is_named_type(t: str) -> bool:
    """Type reconnu par l'IA hors des types connus (« ordre_virement ») : nom exploitable, pas un fourre-tout."""
    return t not in DOC_TYPES and t not in GENERIC_TYPES and 3 <= len(t) <= 60


def type_label(raw, doc_type: str) -> str | None:
    """Intitulé lisible d'un type reconnu par l'IA ; None pour les types connus (libellés côté interface)."""
    if doc_type in DOC_TYPES:
        return None
    label = re.sub(r"\s+", " ", _to_str(raw) or "").strip()[:120]
    return label or doc_type.replace("_", " ").capitalize()


def expected_fields(db, tenant_id: int, doc_type: str, suggested) -> list[str]:
    """Champs attendus pour ce type, ajoutés vides s'ils manquent (« champs manquants ») :
    types connus → liste fixe (rules_service.REQUIRED) ; autres types → champs présents dans au moins
    la moitié des documents validés de ce type (dès 2 documents), complétés par ceux proposés par l'IA."""
    if doc_type in REQUIRED:
        return list(REQUIRED[doc_type])
    if doc_type in DOC_TYPES:
        return []
    out: list[str] = []
    docs = (
        db.query(Document)
        .filter(
            Document.tenant_id == tenant_id, Document.doc_type == doc_type, Document.status.in_(("valide", "integre"))
        )
        .order_by(Document.validated_at.desc())
        .limit(50)
        .all()
    )
    if len(docs) >= 2:
        counts: dict[str, int] = {}
        for d in docs:
            for f in d.fields:
                if (f.value or "").strip():
                    counts[f.name] = counts.get(f.name, 0) + 1
        out = [n for n, c in sorted(counts.items(), key=lambda kv: -kv[1]) if c * 2 >= len(docs)]
    for name in suggested if isinstance(suggested, list) else []:
        name = field_name(name) if isinstance(name, str) else ""
        if re.search(r"[a-z]", name) and name not in out and name not in PLACEHOLDERS and not name.startswith("nom_du"):
            out.append(name)
    return out[:MAX_EXPECTED]


def _to_str(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v).strip().replace("\x00", "")


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


# Mots-outils et vocabulaire métier propres à chaque langue (les mots communs aux deux, comme « total », sont exclus)
FR_WORDS = frozenset(
    [
        "le",
        "la",
        "les",
        "de",
        "des",
        "du",
        "et",
        "en",
        "un",
        "une",
        "pour",
        "par",
        "sur",
        "au",
        "aux",
        "est",
        "sont",
        "avec",
        "dans",
        "ce",
        "cette",
        "qui",
        "que",
        "pas",
        "nous",
        "vous",
        "votre",
        "notre",
        "ou",
        "si",
        "facture",
        "montant",
        "paiement",
        "échéance",
        "tva",
        "prix",
        "quantité",
        "fournisseur",
        "client",
        "commande",
        "livraison",
        "bon",
        "reçu",
        "contrat",
        "hors",
        "taxes",
    ]
)
EN_WORDS = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "in",
        "for",
        "is",
        "are",
        "with",
        "on",
        "by",
        "this",
        "that",
        "from",
        "your",
        "our",
        "or",
        "if",
        "invoice",
        "amount",
        "payment",
        "due",
        "tax",
        "price",
        "quantity",
        "supplier",
        "customer",
        "order",
        "delivery",
        "receipt",
        "contract",
        "bill",
        "vat",
        "subtotal",
    ]
)


def detect_language(text: str, hint: str | None) -> str:
    """fr / en / ar : écriture arabe si elle domine, sinon fréquence des mots propres au français et à l'anglais."""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if ARABIC.match(c)) / len(letters) > 0.3:
        return "ar"
    words = re.findall(r"[^\W\d_]+", text.lower())
    fr = sum(1 for w in words if w in FR_WORDS)
    en = sum(1 for w in words if w in EN_WORDS)
    if fr == en == 0:
        return hint if hint in ("fr", "en", "ar") else "fr"
    return "en" if en > fr else "fr"


def _candidates(value: str, min_len: int = 1) -> set[str]:
    cands = {_norm(value)}
    d = parse_date(value)
    if d:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%Y-%m-%d"):
            cands.add(_norm(d.strftime(fmt)))
        month = FR_MONTHS[d.month - 1]  # date écrite en lettres : « 3 novembre 2017 », « 1er mai 2026 »
        cands |= {_norm(f"{d.day} {month} {d.year}"), _norm(f"{d.day}er {month} {d.year}")}
    # Formes numériques seulement pour une valeur numérique : sinon « Lot II A 12 Antananarivo » serait
    # « retrouvé » dans le texte grâce au seul « 12 »
    n = to_number(value) if len(re.findall(r"[^\W\d_]", value)) <= 3 else None
    if n is not None:
        cands.add(_norm(f"{n:.2f}"))
        if n.is_integer():
            cands.add(_norm(f"{n:.0f}"))
    return {c for c in cands if len(c) >= min_len}


def _grounded(value: str, text: str) -> bool:
    t = _norm(text)
    parts = [p for p in value.split(", ") if p.strip()]
    if len(parts) > 1 and all(any(c in t for c in _candidates(p)) for p in parts):
        return True  # liste assemblée (« Groupe symétrique, Formes multilinéaires ») : chaque élément est dans le texte
    return any(c in t for c in _candidates(value))


def _find_bbox(value: str, words: list[dict], wn: list[str]) -> dict | None:
    cands = _candidates(value, min_len=2)
    if not cands:
        return None
    for i in range(len(words)):
        if not wn[i]:
            continue
        acc = ""
        for j in range(i, min(i + 14, len(words))):
            if words[j]["p"] != words[i]["p"]:
                break
            acc += wn[j]
            if acc in cands:
                box = words[i : j + 1]
                found = {
                    "page": box[0]["p"],
                    "x0": round(min(b["x0"] for b in box), 4),
                    "y0": round(min(b["y0"] for b in box), 4),
                    "x1": round(max(b["x1"] for b in box), 4),
                    "y1": round(max(b["y1"] for b in box), 4),
                }
                confs = [b["c"] for b in box if b.get("c") is not None]
                if confs:  # qualité de lecture de CES mots (le moins bien lu compte : une erreur suffit)
                    found["lecture"] = round(min(confs) / 100, 2)
                return found
            if not any(c.startswith(acc) for c in cands):
                break
    return None


def _parasite(name: str, item) -> bool:
    """Champ inventé par le modèle à partir d'un morceau de texte : nom trop court ou sans lettre
    (« 5 », « pa »), ou nom qui n'est que la valeur (« r_2025_032 » = « R-2025-032 », « recu » = « REÇU »)."""
    value = _to_str(item.get("value") if isinstance(item, dict) else item) or ""
    return len(name) < 3 or not re.search(r"[a-z]", name) or (bool(value) and field_name(value) == name)


def _has_value(item) -> bool:
    v = item.get("value") if isinstance(item, dict) else item
    return bool(_to_str(v))


def _build_fields(
    doc_type: str, raw, text: str, method: str, ocr_conf: float, words: list[dict], expected: list[str] | None = None
) -> dict:
    out: dict[str, tuple[str, float, dict | None]] = {}
    wn = [_norm(w["t"]) for w in words]
    if not isinstance(raw, dict):
        raw = {}
    for name, item in raw.items():
        if len(out) >= MAX_FIELDS:
            break
        name = field_name(name)
        if name in out:
            continue
        if (
            not name
            or name.startswith("nom_du")
            or (name in PLACEHOLDERS and not (name == "nom" and doc_type in NAME_TYPES))
        ):
            continue
        if doc_type in DOC_TYPES - {"autre"} and any(name in only for t, only in TYPE_ONLY.items() if t != doc_type):
            continue  # types connus seulement : une « attestation de formation » garde son champ « formation »
        value, conf = (item.get("value"), item.get("confidence")) if isinstance(item, dict) else (item, None)
        value = _to_str(value)
        if not value:
            continue
        try:
            conf = max(0.0, min(1.0, float(conf)))
        except (TypeError, ValueError):
            conf = 0.8
        if "date" in name and parse_date(value):
            value = parse_date(value).isoformat()
        if name == "iban":
            value = re.sub(r"\s", "", value).upper()
        derived = isinstance(item, dict) and item.get("derived")  # calculé sans IA (nombre d'exercices…)
        grounded = _grounded(value, text)
        if not grounded and not derived:
            if len(value) <= SHORT_VALUE:
                continue  # identifiant, nom, montant ou date absent du texte : inventé (ou recopié d'un exemple)
            conf *= 0.5  # texte long : peut être une reformulation (objet, expérience…)
        bbox = _find_bbox(value, words, wn) if grounded else None
        if method == "ocr":
            # Plafond = qualité de lecture des mots du champ ; à défaut (valeur non localisée), celle de la page
            read = bbox.get("lecture") if bbox else None
            if read is None and ocr_conf > 0:
                read = ocr_conf / 100
            if read is not None:
                conf = min(conf, read)
        out[name] = (value, round(conf, 2), bbox)
    for req in REQUIRED.get(doc_type, []) if expected is None else expected:
        out.setdefault(req, ("", 0.0, None))  # champ manquant : affiché vide, à compléter ou confirmer absent
    return out


def page_starts(text: str, words: list[dict]) -> list[int] | None:
    """Début de chaque page dans le texte (pages séparées par une ligne vide, dans l'ordre) : position du premier mot
    localisé de chaque page, cherché après la page précédente. None si une page n'est pas repérable."""
    firsts: dict[int, str] = {}
    for w in words:
        p, t = w.get("p"), (w.get("t") or "").strip()
        if p and t and p not in firsts:
            firsts[p] = t
    if not firsts:
        return None
    starts, pos = [0], 0
    for p in sorted(firsts)[1:]:
        found = text.find(firsts[p], pos + 1)
        if found < 0:
            return None
        starts.append(found)
        pos = found
    return starts


def page_of(starts: list[int] | None, offset: int | None) -> int | None:
    """Numéro de page (1…n) d'une position du texte ; None sans repère."""
    if not starts or offset is None or offset < 0:
        return None

    return bisect.bisect_right(starts, offset)


def reading_confidence(fields) -> float | None:
    """Confiance de lecture du document : moyenne des confiances des champs lus.

    Confiance d'un champ (_build_fields), le plus petit de :
    - l'association : certitude de l'extracteur (Groq : sa propre estimation, 0,8 s'il n'en donne pas ;
      extraction locale : valeur fixe documentée par règle, ex. 0,85 dans la bonne section d'un CV) ;
    - la lecture : confiance Tesseract du mot le moins bien lu du champ, quand la valeur est localisée sur la
      page ; sinon confiance moyenne de la page ; PDF natif : pas de plafond (texte exact) ;
    divisée par deux si la valeur n'est pas retrouvée dans le texte (reformulation). Un champ vide n'est pas une
    erreur de lecture (c'est l'anomalie « document incomplet ») ; aucun champ lu → None, rien à évaluer.
    Indépendante du risque de fraude : une fausse facture peut être parfaitement lue."""
    confs = [c for value, c, _ in fields if value]
    return round(sum(confs) / len(confs), 2) if confs else None


def _set_stage(db, doc_id: int, stage: str, tenant_id: int | None = None) -> None:
    q = db.query(Document).filter(Document.id == doc_id)
    if tenant_id is not None:
        q = q.filter(Document.tenant_id == tenant_id)
    q.update({"stage": stage})
    db.commit()


NO_TEXT = "Aucun texte lisible détecté dans le document"


def user_error(exc: Exception) -> str:
    """Message d'échec compréhensible, avec la marche à suivre (affiché sur l'import et sur le document)."""
    msg, name = str(exc), type(exc).__name__
    low = msg.lower()
    if msg.startswith(NO_TEXT):
        return f"{NO_TEXT} : page vierge, image trop floue ou trop petite. Numérisez-le en 300 dpi puis réimportez-le."
    if name == "TesseractNotFoundError":
        return "Moteur OCR (Tesseract) introuvable sur le serveur : prévenez l'administrateur."
    if name == "InvalidToken":
        return "Fichier stocké illisible (clé de chiffrement modifiée) : réimportez le document."
    if "encrypted" in low or "password" in low:
        return "PDF protégé par mot de passe : enregistrez-le sans protection puis réimportez-le."
    if name in ("FileDataError", "UnidentifiedImageError", "DecompressionBombError") or "broken" in low:
        return "Fichier endommagé ou illisible : réenregistrez-le (ou exportez-le à nouveau en PDF) puis réimportez-le."
    return f"Échec du traitement : {msg[:400]}. Cliquez sur « Retraiter » ou prévenez l'administrateur."


def process_document(doc_id: int) -> None:
    db = SessionLocal()
    start = time.time()
    try:
        doc = db.get(Document, doc_id)
        if not doc:
            return
        tid = doc.tenant_id
        doc.status, doc.error_message, doc.stage = "processing", None, "ocr"
        db.commit()

        # 1) OCR
        text, method, ocr_conf, words = extract_text(doc.stored_path, doc.mime_type)
        text = text.replace("\x00", "")
        if not text.strip():
            raise ValueError(NO_TEXT)

        # 2) IA
        _set_stage(db, doc_id, "ia", tid)
        heur = heuristic_extract(text)
        engine = f"groq:{ai_config.active_model(tid)}"
        try:
            result = extract_with_llm(text, document_id=doc.id)
            if not isinstance(result, dict):
                raise ValueError("Réponse JSON inattendue")
            if not isinstance(result.get("fields"), dict):
                result["fields"] = {}
        except LLMBlocked as exc:
            log.info("Document %s gardé en local : %s", doc_id, exc)
            result, engine = heur, "heuristique (local)"
        except Exception as exc:
            log.warning("Groq indisponible (%s) → extraction heuristique", exc)
            result, engine = heur, "heuristique"
        else:
            result["fields"] = {
                field_name(k): v for k, v in result["fields"].items() if not _parasite(field_name(k), v)
            }
            added = 0
            # Même valeur déjà extraite sous un autre nom (« signature_authorisee », « date »…) : pas de doublon
            seen = {
                _norm(_to_str(v.get("value") if isinstance(v, dict) else v) or "") for v in result["fields"].values()
            }
            for name, item in heur["fields"].items():
                cur = result["fields"].get(name)
                cur_value = _to_str(cur.get("value") if isinstance(cur, dict) else cur)
                if cur_value and _grounded(cur_value, text):
                    continue  # valeur de l'IA retrouvée dans le texte : elle prime
                value = _norm(_to_str(item.get("value")) or "")
                if not cur_value and value in seen:
                    continue
                result["fields"][name] = item  # vide, ou valeur de l'IA absente du texte (déformée/inventée)
                seen.add(value)
                added += 1
            llm_type = normalize_type(result.get("doc_type"))
            if (
                heur["doc_type"] in ("releve_bancaire", "cv", "contrat")
                or is_named_type(heur["doc_type"])
                or heur.get("from_title")
            ):
                # On fait confiance aux mots-clés spécifiques (CV, Contrat, Relevé) et au titre du document
                # (« REÇU », « Autorisation d'ordre de virement ») plutôt qu'au modèle qui peut halluciner
                # (un reçu qui cite « Règlement de la facture n° … » n'est pas une facture)
                result["doc_type"] = heur["doc_type"]
                result["doc_type_label"] = heur.get("doc_type_label") or result.get("doc_type_label")
            elif (llm_type in DOC_TYPES - {"autre"} and has_type_evidence(llm_type, text)) or is_named_type(llm_type):
                # Type connu seulement avec un indice dans le texte (sinon le modèle classe un schéma en
                # « cv »), ou type précis reconnu par l'IA (ordre_virement…)
                result["doc_type"] = llm_type
            else:
                result["doc_type"] = heur["doc_type"]
            # « Titre » qui n'est que le type (« Enoncés ») : le vrai titre lu en tête de page le remplace
            ttl, h_ttl = result["fields"].get("titre"), heur["fields"].get("titre")
            label = heur.get("doc_type_label") or result.get("doc_type_label") or ""
            if (
                isinstance(ttl, dict)
                and h_ttl
                and _norm(str(ttl.get("value") or "")) in (_norm(label), _norm(result["doc_type"]))
            ):
                result["fields"]["titre"] = h_ttl
            if added:
                engine += "+regex"

        # Champs lus d'après la mise en page (« Nom* : ____ ») : un champ vide sur le document reste vide,
        # quelle que soit la « valeur » proposée par l'IA (texte imprimé : en-tête, options, pied de page)
        form = heur.get("form") or {}
        blank = [n for n, v in form.items() if v == ""]  # vides certains (None : valeur peut-être ailleurs)
        unknown = [n for n, v in form.items() if v is None]
        # Libellés denses (un vrai formulaire), pas quelques phrases à deux-points dans un long texte rédigé
        if (
            len(form) >= 3
            and len(text) <= len(form) * FORM_CHARS_PER_FIELD
            and len(blank) * 100 >= len(form) * BLANK_FORM_PCT
        ):
            # Formulaire (presque) vierge : seules les valeurs réellement écrites sont gardées
            kept = {n: {"value": v, "confidence": 0.9} for n, v in form.items() if v}
            if "intitule" in heur["fields"]:
                kept["intitule"] = heur["fields"]["intitule"]
            result["fields"] = kept
        else:
            for n in blank:
                result["fields"].pop(n, None)

        # 3) Champs, règles, anomalies
        _set_stage(db, doc_id, "regles", tid)
        doc = db.get(Document, doc_id)
        doc_type = normalize_type(result.get("doc_type", "autre"))
        doc.doc_type = doc_type if doc_type in DOC_TYPES or is_named_type(doc_type) else "autre"
        doc.doc_type_label = type_label(result.get("doc_type_label"), doc.doc_type)
        doc.language = detect_language(text, str(result.get("language") or ""))
        doc.ocr_text, doc.ocr_method, doc.ocr_confidence, doc.engine = text, method, ocr_conf, engine
        doc.page_starts = page_starts(text, words)
        doc.had_corrections = False
        # Structure détaillée : seulement quand le type retenu est celui qui l'a produite
        structured = result.get("structured") or heur.get("structured")
        doc.structured = structured if structured and structured.get("type") == doc.doc_type else None

        for f in list(doc.fields):
            db.delete(f)
        db.flush()
        db.expire(doc, ["fields"])

        expected = expected_fields(db, tid, doc.doc_type, result.get("champs_attendus"))
        expected += [n for n in blank + unknown if n not in expected]  # libellés du document sans valeur : listés
        # Harmonisation (toutes extractions, Groq ou locale) : correspondances validées pour le type retenu ;
        # le nom lu sur le document et la règle appliquée sont conservés avec le champ (traçabilité)
        result["fields"] = alias_service.apply(doc.doc_type, result.get("fields") or {})
        origin = {
            field_name(n): (item.get("source_name"), item.get("alias_rule"))
            for n, item in result["fields"].items()
            if isinstance(item, dict) and item.get("source_name")
        }
        built = _build_fields(doc.doc_type, result.get("fields", {}), text, method, ocr_conf, words, expected)
        for name, (value, conf, bbox) in built.items():
            source_name, alias_rule = origin.get(name, (None, None))
            db.add(
                ExtractionField(
                    tenant_id=tid,
                    document_id=doc.id,
                    name=name,
                    value=value,
                    original_value=value,
                    confidence=conf,
                    bbox=bbox,
                    source_name=source_name,
                    alias_rule_id=alias_rule,
                    status="ok" if (value and conf >= settings.CONFIDENCE_THRESHOLD) else "a_verifier",
                )
            )
        db.flush()
        db.expire(doc, ["fields"])

        # Lignes d'articles (tableaux multi-lignes)
        try:
            from app.features.extraction.lines import extract_lines, save_lines

            lines = extract_lines(text)
            if lines:
                save_lines(db, doc, lines)
        except Exception as exc:
            log.warning("Extraction multi-lignes ignorée : %s", exc)

        refresh_anomalies(db, doc)
        # Analyse des suggestions de règles (règles fixes) : n'agit ni sur le document ni sur ses anomalies
        from app.features.rules.suggestions import analyze_safely

        analyze_safely(db, doc)
        doc.global_confidence = reading_confidence(built.values())
        doc.status, doc.stage = "a_valider", "done"
        doc.processing_seconds = round(time.time() - start, 1)
        located = sum(1 for _, _, b in built.values() if b)
        db.add(
            ValidationEvent(
                tenant_id=tid,
                document_id=doc.id,
                user_id=None,
                action="extraction",
                details={"engine": engine, "ocr": method, "champs": len(built), "zones": located},
            )
        )
        audit_service.log_action(
            db, None, "document.processed", "document", doc.id, {"engine": engine, "type": doc.doc_type}, tenant_id=tid
        )
        db.commit()
    except Exception as exc:
        log.exception("Échec du traitement du document %s", doc_id)
        db.rollback()
        doc = db.get(Document, doc_id)
        if doc:
            doc.status, doc.error_message, doc.stage = "erreur", user_error(exc)[:500], None
            db.commit()
    finally:
        db.close()
