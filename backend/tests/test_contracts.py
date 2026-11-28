"""Analyse des contrats : classification, extraction, clauses, risques, échéances, rattachement, IA, permissions."""

import datetime as dt
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.features.contracts import ai, clauses, compliance, deadlines, extract, risks, service, taxonomy
from app.features.contracts.taxonomy import classify

TODAY = dt.date(2026, 11, 26)

CONTRACT = """CONTRAT DE PRESTATION DE SERVICES
Référence : PS-2026-0101     Date de signature : 2 novembre 2026
ENTRE LES SOUSSIGNÉS
1. Le Prestataire : ALPHA CONSEIL SARL, représentée par M. Rabe, ci-après « le Prestataire ».
2. Le Client : BETA INDUSTRIES SA, représentée par Mme Rasoa, ci-après « le Client ».
IL A ÉTÉ CONVENU CE QUI SUIT :
Article 1 — Objet
Le présent contrat a pour objet la maintenance du parc informatique du Client.
Article 2 — Durée
Le contrat prend effet le 1er décembre 2026 pour une durée de douze (12) mois, jusqu'au 30 novembre 2027.
Il est renouvelé par tacite reconduction, sauf dénonciation avec un préavis de trois (3) mois.
Article 3 — Prix
Le montant total est de 12 000 000 MGA, payable le 5 de chaque mois.
Article 4 — Pénalités
Tout retard entraîne des pénalités de 15 % du montant dû.
Article 5 — Résiliation
Le Client peut résilier le contrat à tout moment sans préavis.
Article 6 — Responsabilité
Le Prestataire ne saurait être tenu responsable des pertes de données.
SIGNATURES
Fait à Antananarivo, le 2 novembre 2026
Signature : ________
"""


def ident_of(text: str, values: dict | None = None, validated: bool = False) -> dict:
    return extract.identify(text, None, values or {}, validated)


# --- 1. Classification ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "category", "subtype"),
    [
        ("CONTRAT DE VENTE DE MARCHANDISES", "commercial", "Contrat de vente"),
        ("CONTRAT DE DISTRIBUTION EXCLUSIVE", "commercial", "Contrat de distribution"),
        ("CONTRAT DE MAINTENANCE INFORMATIQUE", "prestation", "Contrat de maintenance"),
        ("CONTRAT DE PRESTATION DE SERVICES", "prestation", "Prestation de services"),
        ("CONTRAT DE TRAVAIL À DURÉE DÉTERMINÉE", "travail", "CDD"),
        ("CONVENTION DE STAGE", "travail", "Contrat de stage"),
        ("BAIL COMMERCIAL", "location", "Bail commercial"),
        ("CONTRAT DE LOCATION DE VÉHICULE", "location", "Location de véhicule"),
        ("CONTRAT D'APPROVISIONNEMENT", "achat", "Contrat d'approvisionnement"),
        ("CONTRAT DE PRÊT", "financement", "Contrat de prêt"),
        ("CONVENTION DE FINANCEMENT", "financement", "Convention de financement"),
        ("CONTRAT DE SOUS-TRAITANCE", "sous_traitance", "Contrat de sous-traitance"),
        ("ACCORD DE CONFIDENTIALITÉ", "confidentialite", "Accord de confidentialité (NDA)"),
        ("CONTRAT D'ASSURANCE MULTIRISQUE", "assurance", "Assurance de biens"),
        ("CONTRAT DE TRANSPORT DE MARCHANDISES", "transport", "Contrat de transport"),
        ("CONTRAT DE LOGISTIQUE", "transport", "Contrat de logistique"),
    ],
)
def test_ten_categories(title, category, subtype):
    c = classify(f"{title}\nEntre les soussignés …\nArticle 1 — Objet", "contrat")
    assert (c.kind, c.category, c.subtype) == ("principal", category, subtype)


@pytest.mark.parametrize(
    ("title", "complement"),
    [
        ("AVENANT N°2 AU CONTRAT DE MAINTENANCE", "avenant"),
        ("ANNEXE 1 — Liste des équipements", "annexe"),
        ("PROTOCOLE D'ACCORD", "protocole"),
        ("ACCORD DE RÉSILIATION", "accord_resiliation"),
        ("LETTRE DE MISE EN DEMEURE", "mise_en_demeure"),
        ("CAHIER DES CHARGES", "cahier_des_charges"),
    ],
)
def test_complementary_documents(title, complement):
    c = classify(f"{title}\nRéférence : CT-2026-00074", "autre")
    assert (c.kind, c.complement) == ("complementaire", complement)


@pytest.mark.parametrize("doc_type", ["facture", "bon_commande", "bon_livraison", "recu"])
def test_financial_documents_are_never_contracts(doc_type):
    text = "FACTURE N° 12\nConformément au contrat CT-2026-00074 entre les soussignés, article 1."
    assert classify(text, doc_type).kind == "non_contractuel"
    assert classify(text, "autre").kind == "non_contractuel"  # titre « FACTURE » : même sans type enregistré


def test_unknown_category_is_not_forced():
    c = classify("CONTRAT\nEntre les soussignés X et Y\nArticle 1 — Objet : divers", "contrat")
    assert (c.kind, c.category, c.label) == ("principal", "indetermine", "Type non déterminé")


# --- Extraction ---------------------------------------------------------------------------------------------------


def test_identification_with_evidence():
    i = ident_of(CONTRACT)
    assert i["reference"]["value"] == "PS-2026-0101"
    assert [p["name"] for p in i["parties"]] == ["ALPHA CONSEIL SARL", "BETA INDUSTRIES SA"]
    assert i["signature_date"]["value"] == "2026-11-02"
    assert (i["start_date"]["value"], i["end_date"]["value"]) == ("2026-12-01", "2027-11-30")
    assert i["duration_months"] == 12
    assert i["amount"]["value"] == "12 000 000 MGA" and i["amount"]["status"] == "trouve"
    assert "maintenance du parc" in i["subject"]["value"]
    assert i["reference"]["excerpt"] and i["reference"]["page"] == 1


def test_field_and_text_contradiction_is_flagged():
    i = ident_of(CONTRACT, {"date_fin": "2026-11-12"})
    assert i["end_date"]["status"] == "a_verifier" and i["end_date"]["value"] == "2027-11-30"
    validated = ident_of(CONTRACT, {"date_fin": "2026-11-12"}, validated=True)
    assert validated["end_date"]["value"] == "2026-11-12"  # valeur validée par un humain conservée


def test_absent_information_is_not_invented():
    i = ident_of("CONTRAT\nEntre les soussignés\nArticle 1 — Objet\nFourniture de matériel.")
    for key in ("reference", "signature_date", "amount", "start_date", "end_date"):
        assert i[key]["value"] is None and i[key]["status"] == "non_detecte"


# --- Clauses, risques -----------------------------------------------------------------------------------------------


def test_clauses_are_real_passages():
    c = clauses.analyse(CONTRACT, None)
    types = {k for x in c["clauses"] for k in x["types"]}
    assert {"objet", "duree", "paiement", "penalites", "resiliation", "responsabilite"} <= types
    assert all(x["excerpt"] and x["page"] == 1 for x in c["clauses"])


def test_risks_are_justified():
    i = ident_of(CONTRACT)
    found = {r["code"]: r for r in risks.detect(CONTRACT, None, "prestation", i, clauses.analyse(CONTRACT, None))}
    assert found["renouvellement_auto"]["level"] == "modere"  # préavis de 3 mois identifié
    assert found["resiliation_unilaterale"]["level"] == "eleve"
    assert found["penalites_elevees"]["level"] == "modere"
    assert found["exclusion_responsabilite"]["level"] == "modere"
    assert all(r["explanation"] and r["recommendation"] for r in found.values())
    assert found["resiliation_unilaterale"]["excerpt"]


def test_renewal_without_notice_is_high():
    text = CONTRACT.replace(", sauf dénonciation avec un préavis de trois (3) mois", "")
    i = ident_of(text)
    codes = {r["code"]: r["level"] for r in risks.detect(text, None, "prestation", i, clauses.analyse(text, None))}
    assert codes["renouvellement_sans_preavis"] == "eleve"


def test_missing_essential_clauses():
    text = "CONTRAT DE PRESTATION DE SERVICES\nLe Prestataire : A SARL\nLe Client : B SA\nArticle 1 — Objet\nConseil."
    i = ident_of(text)
    codes = {r["code"] for r in risks.detect(text, None, "prestation", i, clauses.analyse(text, None))}
    assert {"absence_paiement", "absence_resiliation", "absence_responsabilite", "signatures_absentes"} <= codes


# --- Échéances --------------------------------------------------------------------------------------------------


def test_deadlines_and_alerts():
    t = deadlines.track(CONTRACT, None, ident_of(CONTRACT), TODAY)
    items = {i["kind"]: i for i in t["items"]}
    assert items["debut"]["date"] == "2026-12-01" and items["debut"]["alert"]  # dans 5 jours
    assert items["preavis"]["date"] == "2027-09-01" and items["preavis"]["computed"]
    assert items["renouvellement"]["date"] == "2027-12-01"
    assert t["payments"][0]["date"] == "2026-12-05"
    assert t["lifecycle"] == "a_venir"


def test_no_alert_without_identified_date():
    text = "CONTRAT DE PRESTATION\nRenouvelé par tacite reconduction, préavis de deux (2) mois."
    t = deadlines.track(text, None, ident_of(text), TODAY)
    assert not t["alerts"]
    assert all(i["date"] is None for i in t["items"] if i["kind"] in ("renouvellement", "preavis"))


# --- Conformité ---------------------------------------------------------------------------------------------------


def test_compliance_checks_amounts_and_rules():
    text = CONTRACT + "\nUn acompte de 50 % à la commande, soit 6 000 000 MGA."
    rule = SimpleNamespace(name="Référence obligatoire", doc_type="contrat", field="reference", operator="required",
                           value=None, severity="haute", active=True)  # fmt: skip
    checks = {c["label"]: c["result"] for c in compliance.check(text, "prestation", ident_of(text), [rule],
                                                                {"reference": "PS-2026-0101"})}  # fmt: skip
    assert checks["Cohérence des montants"] == "ok"
    assert checks["Cohérence des dates"] == "ok"
    assert checks["Signatures attendues"] == "a_verifier"  # jamais « signé » d'après le seul texte
    assert checks["Règle « Référence obligatoire »"] == "ok"


# --- Rattachement des avenants --------------------------------------------------------------------------------------


def test_amendment_is_linked_to_its_contract():
    principals = [(1, "PS20260101", "PS-2026-0101", {"alpha conseil sarl", "beta industries sa"}),
                  (2, "CT202600074", "CT-2026-00074", {"digitaly services sarl", "entreprise ravinala"})]  # fmt: skip
    assert service.match_parent("AVENANT N°1 au contrat CT-2026-00074", set(), principals, 9)[0] == 2
    by_parties = service.match_parent("AVENANT", {"alpha conseil sarl", "beta industries sa"}, principals, 9)
    assert by_parties[0] == 1 and "à vérifier" in by_parties[1]
    assert service.match_parent("AVENANT", {"inconnu"}, principals, 9) == (None, None)


# --- Documents incomplets, IA, permissions --------------------------------------------------------------------------


def test_incomplete_document_does_not_crash():
    doc = SimpleNamespace(ocr_text="", page_starts=None, doc_type="contrat", doc_type_label=None, status="a_valider",
                          fields=[])  # fmt: skip
    cls, result = service.build(doc, [], TODAY)
    assert cls.category == "indetermine"
    assert "Texte lu très court" in result["warnings"][0]
    assert any(r["code"] == "parties_incompletes" for r in result["risks"])


def test_ai_review_is_refused_by_default_policy(monkeypatch):
    calls = []
    monkeypatch.setattr(ai.llm_guard, "trace", lambda *a, **k: calls.append(a))
    monkeypatch.setattr(ai.llm, "_chat", lambda *a, **k: pytest.fail("rien ne doit partir vers Groq"))
    out = ai.review(CONTRACT, "contrat", 1)  # GROQ_ALLOWED_TYPES n'inclut pas « contrat »
    assert out["used"] is False and "analyse locale" in out["reason"]
    assert calls and calls[0][0] == "llm.blocked"


def test_ai_review_keeps_only_verified_citations(monkeypatch):
    monkeypatch.setattr(ai.llm_guard, "blocked_reason", lambda *a, **k: None)
    answer = (
        '{"clauses": [{"type": "resiliation", "citation": "Le Client peut résilier le contrat à tout moment"}],'
        ' "risques": [{"niveau": "eleve", "titre": "Résiliation", "explication": "x", "recommandation": "y",'
        ' "citation": "Le Client peut résilier le contrat à tout moment sans préavis"},'
        ' {"niveau": "eleve", "titre": "Inventé", "explication": "x", "recommandation": "y",'
        ' "citation": "Le Prestataire verse une garantie bancaire de 50 millions"}]}'
    )
    monkeypatch.setattr(ai.llm, "_chat", lambda *a, **k: answer)
    out = ai.review(CONTRACT, "contrat", 1)
    assert out["used"] and len(out["clauses"]) == 1 and len(out["risks"]) == 1 and out["rejected"] == 1


def test_ai_provider_errors_are_not_exposed(monkeypatch):
    monkeypatch.setattr(ai.llm_guard, "blocked_reason", lambda *a, **k: None)

    def boom(*a, **k):
        raise RuntimeError("Groq HTTP 401 : invalid api key gsk_secret")

    monkeypatch.setattr(ai.llm, "_chat", boom)
    out = ai.review(CONTRACT, "contrat", 1)
    assert out["used"] is False and "gsk_" not in out["reason"] and "401" not in out["reason"]


def test_permissions():
    from app.core.deps import require_roles
    from app.features.contracts.router import READ, WRITE

    read, write = require_roles(*READ), require_roles(*WRITE)
    assert read(SimpleNamespace(role="auditeur")).role == "auditeur"
    for check, role in ((read, "operateur"), (write, "auditeur"), (write, "operateur")):
        with pytest.raises(HTTPException) as exc:
            check(SimpleNamespace(role=role))
        assert exc.value.status_code == 403


def test_excluded_types_are_not_candidates():
    assert not service.is_candidate(SimpleNamespace(doc_type="facture", doc_type_label=None))
    assert service.is_candidate(SimpleNamespace(doc_type="avenant_au_contrat", doc_type_label=None))
    assert taxonomy.CATEGORY_LABELS["indetermine"] == "Type non déterminé"
