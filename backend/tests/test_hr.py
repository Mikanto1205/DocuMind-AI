"""Analyse RH : catégories, identification des employés, bulletin de paie, analyse croisée, période, permissions."""

import datetime as dt
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.features.hr import cross, people, taxonomy
from app.features.hr.router import READ, bounds

SLIP = """BULLETIN DE PAIE
SALARIÉ
Feno Rakotoarisoa
Matricule : EMP-0062
Type de contrat : CDI
Période de paie : Novembre 2026
Montant (MGA)
Salaire de base (16 au 30/11)
15 jours
Prorata
625 000
Indemnité de transport
Forfait
60 000
Prime de performance
Forfait
50 000
Salaire brut
735 000
Cotisations salariales (exemple)
5 %
36 750
TOTAL DES RETENUES
36 750
NET À PAYER
698 250
Net à payer en lettres : six cent quatre-vingt-dix-huit mille."""
CONTRACT = """CONTRAT DE TRAVAIL À DURÉE INDÉTERMINÉE
Le Salarié : M. Feno Rakotoarisoa, ci-après « le Salarié ».
L'Employeur engage le Salarié en qualité de Technicien support informatique, à compter du 16 novembre 2026.
Le Salarié percevra un salaire mensuel brut de 1 250 000 MGA."""
ATTESTATION = """ATTESTATION DE TRAVAIL
atteste par la présente que :
Monsieur Feno Rakotoarisoa
Matricule : EMP-0062
Date d'entrée : 16 novembre 2026
Fait à Antananarivo, le 12 novembre 2026"""


def hr(i, category, label, text, values=None, person="mat:EMP-0062"):
    return cross.HrDoc(i, f"u{i}", f"doc{i}.pdf", category, label, text, values or {}, person)


# --- Catégories ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("doc_type", "title", "category", "label"),
    [
        ("bulletin_de_paie", "BULLETIN DE PAIE", "paie", "Bulletin de paie"),
        ("contrat", "CONTRAT DE TRAVAIL À DURÉE DÉTERMINÉE", "contrats", "CDD"),
        ("attestation_de_travail", "ATTESTATION DE TRAVAIL", "administratif", "Attestation de travail"),
        ("cv", "CURRICULUM VITAE", "recrutement", "CV"),
        ("autre", "DEMANDE DE CONGÉ", "conges", "Demande de congé"),
        ("autre", "RELEVÉ DE POINTAGE — OCTOBRE", "presence", "Relevé de pointage"),
        ("autre", "ATTESTATION DE FORMATION", "formation", "Attestation de formation"),
        ("autre", "FICHE D'ÉVALUATION ANNUELLE", "evaluation", "Évaluation professionnelle"),
        ("autre", "LETTRE DE DÉMISSION", "depart", "Lettre de démission"),
        ("autre", "FICHE INDIVIDUELLE DU PERSONNEL", "personnel", "Fiche individuelle"),
        ("autre", "RAPPORT D'ACCIDENT DU TRAVAIL", "sante", "Accident du travail"),
        ("autre", "LETTRE D'AVERTISSEMENT", "disciplinaire", "Lettre d'avertissement"),
    ],
)
def test_hr_categories(doc_type, title, category, label):
    c = taxonomy.classify(doc_type, None, "scan.pdf", title, {}, "travail" if doc_type == "contrat" else None)
    assert (c.category, c.label) == (category, label)


def test_non_hr_documents_are_ignored():
    assert taxonomy.classify("facture", None, "f.pdf", "FACTURE", {}) is None
    assert taxonomy.classify("contrat", None, "c.pdf", "CONTRAT COMMERCIAL", {}, "achat") is None
    assert taxonomy.classify("formulaire", None, "adhesion.png", "FORMULAIRE D'ADHÉSION", {}) is None
    assert len(taxonomy.CATEGORIES) == 12 and sum(taxonomy.PRIORITY.values()) == 8


# --- Employés -----------------------------------------------------------------------------------------------------


def test_identity_and_merge_by_matricule():
    slip = people.identity(SLIP, {"matricule": "EMP-0062", "type_de_contrat": "CDI"})
    att = people.identity(ATTESTATION, {})
    con = people.identity(CONTRACT, {"le_salarie": "M. Feno Rakotoarisoa, domicilié à Ambohibao"})
    assert slip["name"] == att["name"] == con["name"] == "Feno Rakotoarisoa"
    assert att["matricule"] == "EMP-0062" and att["entry"] == "2026-11-16"
    assert con["function"] == "Technicien support informatique"
    merged = people.merge([(1, slip), (2, att), (3, con)])
    assert len(merged) == 1 and merged[0].documents == [1, 2, 3] and merged[0].matricule == "EMP-0062"


def test_no_employee_without_a_name_or_matricule():
    assert people.merge([(1, people.identity("Document sans identité", {}))]) == []


# --- Bulletin et analyse croisée -----------------------------------------------------------------------------------


def test_payslip_amounts_are_read_not_computed():
    p = cross.payslip(SLIP, {"periode_de_paie": "Novembre 2026"})
    assert (p["base"], p["gross"], p["net"], p["deductions"], p["prorata_days"]) == (625000, 735000, 698250, 36750, 15)
    assert [b["amount"] for b in p["bonuses"]] == [60000, 50000]
    assert p["currency"] == "MGA" and cross.month_of(p["period"], None) == "2026-11"


def test_salary_gap_explained_by_prorata():
    out = cross.compare([hr(1, "contrats", "CDI", CONTRACT), hr(2, "paie", "Bulletin de paie", SLIP)])
    salary = next(c for c in out if c["kind"] == "salaire")
    assert salary["status"] == "explique" and "prorata" in salary["explanation"]


def test_salary_gap_without_explanation_and_with_amendment():
    slip = SLIP.replace("15 jours\nProrata\n625 000", "\n\n900 000")
    gap = next(c for c in cross.compare([hr(1, "contrats", "CDI", CONTRACT), hr(2, "paie", "Bulletin", slip)])
               if c["kind"] == "salaire")  # fmt: skip
    assert gap["status"] == "ecart" and gap["level"] == "modere"
    docs = [hr(1, "contrats", "CDI", CONTRACT), hr(2, "paie", "Bulletin", slip),
            hr(3, "contrats", "Avenant au contrat de travail", "AVENANT")]  # fmt: skip
    with_amendment = next(c for c in cross.compare(docs) if c["kind"] == "salaire")
    assert with_amendment["level"] == "faible" and "avenant" in with_amendment["explanation"]


def test_attestation_dated_before_entry_is_flagged():
    out = cross.compare([hr(1, "administratif", "Attestation de travail", ATTESTATION, {"date_d_entree": "2026-11-16"}),
                         hr(2, "contrats", "CDI", CONTRACT)])  # fmt: skip
    kinds = {c["kind"]: c for c in out}
    assert kinds["attestation"]["status"] == "ecart"
    assert kinds["entree"]["status"] == "concorde"


def test_different_people_are_not_compared():
    out = cross.compare([hr(1, "contrats", "CDI", CONTRACT, person="a"), hr(2, "paie", "Bulletin", SLIP, person="b")])
    assert not [c for c in out if c["kind"] == "salaire"]


# --- Période et permissions -----------------------------------------------------------------------------------------


def test_period_bounds():
    start, end = bounds("60", None, None)
    assert (end - start).days == 59
    assert bounds("all", None, None) == (None, None)
    with pytest.raises(HTTPException):
        bounds("custom", dt.date(2026, 2, 1), dt.date(2026, 1, 1))


def test_permissions():
    from app.core.deps import require_roles

    check = require_roles(*READ)
    assert check(SimpleNamespace(role="auditeur")).role == "auditeur"
    with pytest.raises(HTTPException):
        check(SimpleNamespace(role="operateur"))
