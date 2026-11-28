"""Employés identifiés dans les documents RH : nom, matricule, fonction, service, type de contrat, entrée.

Un employé n'existe que s'il est nommé dans un document du personnel (contrat, bulletin, attestation…) ; un CV ou
une lettre de motivation désigne un candidat, pas un employé. Les documents d'une même personne sont regroupés par
matricule, sinon par nom (sans civilité ni accents)."""

import re
from dataclasses import dataclass, field

from app.features.contracts.text import date_after, fold

NAME_FIELDS = ("le_salarie", "salarie", "nom_du_salarie", "employe", "nom_employe", "nom_et_prenom", "beneficiaire")
TITLE = re.compile(r"^(m\.|mme|mlle|monsieur|madame|mr)\s+", re.I)
SALARIE_BLOCK = re.compile(r"^\s*SALARI[ÉE]E?\s*\n\s*([A-ZÀ-Ý][^\n:]{3,50})$", re.M)
# Nom sur une seule ligne (espaces simples) : « Monsieur Feno Rakotoarisoa » sans la ligne « Matricule » suivante
CIVILITY_NAME = re.compile(r"(?:Monsieur|Madame|M\.|Mme)[ \t]+([A-ZÀ-Ý][a-zà-ÿ'’-]+(?:[ \t]+[A-ZÀ-Ý][\wÀ-ÿ'’-]+){1,3})")
MATRICULE = re.compile(r"matricule\s*:?\s*([A-Z0-9][A-Z0-9/_-]{2,20})", re.I)
FUNCTION_TEXT = re.compile(r"(?:en qualit[ée] de|poste\s*:|fonction\s*:)\s*([^,.;\n]{4,80})", re.I)
CONTRACT_TYPE = re.compile(r"\b(CDI|CDD|stage|apprentissage|int[ée]rim)\b", re.I)


def clean_name(raw: str | None) -> str | None:
    if not raw:
        return None
    name = TITLE.sub("", raw.split(",")[0].strip()).strip(" .:")
    return name if len(name) >= 4 and re.search(r"[A-Za-zÀ-ÿ]{2,}", name) else None


def key_of(name: str) -> str:
    return re.sub(r"[^a-z]", "", fold(name))


@dataclass
class Person:
    key: str
    name: str
    matricule: str | None = None
    function: str | None = None
    department: str | None = None
    contract_type: str | None = None
    entry: str | None = None
    documents: list[int] = field(default_factory=list)


def identity(text: str, values: dict) -> dict:
    """Ce qu'un document dit de la personne concernée (valeurs absentes = None, jamais devinées)."""
    name = next((clean_name(values[f]) for f in NAME_FIELDS if values.get(f)), None)
    if not name and (m := SALARIE_BLOCK.search(text or "")):
        name = clean_name(m.group(1))
    if not name and (m := re.search(r"atteste[^\n]{0,80}\n?\s*" + CIVILITY_NAME.pattern, text or "", re.I)):
        name = clean_name(m.group(1))
    mat = values.get("matricule") or ((m := MATRICULE.search(text or "")) and m.group(1))
    function = values.get("poste") or values.get("fonction") or values.get("profession")
    if not function and (m := FUNCTION_TEXT.search(text or "")):
        function = m.group(1).strip()
    ctype = values.get("type_de_contrat") or ""
    m = CONTRACT_TYPE.search(ctype) or CONTRACT_TYPE.search(fold(ctype).replace("duree indeterminee", "CDI"))
    entry = values.get("date_d_entree") or values.get("date_entree")
    if not entry and (hit := date_after(text or "", r"date d.entr[ée]e\s*:?|depuis le", 30)):
        entry = hit[3].isoformat()
    return {
        "name": name,
        "matricule": mat or None,
        "function": function.strip() if function else None,
        "department": values.get("service") or values.get("departement") or values.get("direction"),
        "contract_type": m.group(1).upper().replace("STAGE", "Stage") if m else None,
        "entry": entry,
    }


def merge(records: list[tuple[int, dict]]) -> list[Person]:
    """Regroupe les identités : par matricule ; un document sans matricule rejoint le matricule déjà associé à ce
    nom ailleurs, sinon il est regroupé par nom."""
    name_to_mat = {
        key_of(i["name"]): i["matricule"].upper() for _, i in records if i.get("name") and i.get("matricule")
    }
    people: dict[str, Person] = {}
    for doc_id, ident in records:
        name, mat = ident.get("name"), (ident.get("matricule") or "").upper() or None
        if not name and not mat:
            continue
        mat = mat or name_to_mat.get(key_of(name))
        key = f"mat:{mat}" if mat else f"nom:{key_of(name)}"
        p = people.setdefault(key, Person(key=key, name=name or mat, matricule=mat))
        if name and p.name == p.matricule:
            p.name = name
        for attr in ("function", "department", "contract_type", "entry"):
            if ident.get(attr) and not getattr(p, attr):
                setattr(p, attr, ident[attr])
        p.documents.append(doc_id)
    return list(people.values())
