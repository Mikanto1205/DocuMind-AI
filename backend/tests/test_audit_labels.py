"""Journal d'audit : libellés précis des actions et rôle de l'auteur à la date de l'événement."""

from types import SimpleNamespace

import pytest

from app.features.audit import labels


def entry(action, details=None, i=1):
    return SimpleNamespace(id=i, action=action, details=details or {})


@pytest.mark.parametrize(
    ("action", "details", "previous", "expected"),
    [
        ("document.validate", {}, None, "Document validé"),
        ("auth.login_failed", {"ip": "x"}, None, "Échec de connexion"),
        ("user.update", {"role": "superviseur"}, "operateur", "Rôle utilisateur modifié"),
        ("user.update", {"role": "operateur"}, "operateur", "Compte utilisateur modifié"),
        ("user.update", {"password": "modifié"}, None, "Compte utilisateur modifié (mot de passe)"),
        ("user.update", {"is_active": False}, None, "Compte utilisateur désactivé"),
        ("rule.toggle", {"active": True}, None, "Règle métier activée"),
        ("export", {"format": "csv"}, None, "Documents validés exportés (CSV)"),
    ],
)
def test_actions_are_described_precisely(action, details, previous, expected):
    assert labels.label(entry(action, details), previous) == expected


def test_unknown_action_is_shown_without_inventing_a_meaning():
    assert labels.label(entry("bank.reconcile")) == "Bank : reconcile"


def test_every_label_is_specific():
    generic = {"Modification", "Création", "Suppression", "Mise à jour"}
    assert not generic & set(labels.ACTIONS.values())


def test_label_search_matches_codes():
    assert labels.matching_actions("document validé") == ["document.validate"]
    assert "auth.login_failed" in labels.matching_actions("ECHEC DE CONNEXION")


def test_role_at_event_time():
    h = labels.RoleHistory.__new__(labels.RoleHistory)
    h.changes = {7: [(10, "operateur"), (50, "superviseur")], 8: [(5, "admin")]}
    assert h.at(7, 30, current="superviseur") == ("operateur", "historique")  # avant la promotion
    assert h.at(7, 60, current="superviseur") == ("superviseur", "historique")
    assert h.at(7, 3, current="superviseur") == ("superviseur", "actuel_non_trace")  # antérieur à toute trace
    assert h.at(9, 3, current="auditeur") == ("auditeur", "actuel")  # jamais modifié : rôle actuel exact
    assert h.before(7, 50) == "operateur"


@pytest.mark.parametrize(
    ("action", "cat", "res"),
    [
        ("auth.login", "connexion", "reussie"),
        ("auth.login_failed", "connexion", "echouee"),
        ("document.upload", "creation", "reussie"),
        ("document.correction", "modification", "reussie"),
        ("document.delete", "suppression", "reussie"),
        ("document.validate", "validation", "reussie"),
        ("audit.export", "telechargement", "reussie"),
        ("quality.finetune_download", "telechargement", "reussie"),
        ("assistant.ask", "consultation", "reussie"),
        ("llm.blocked", "envoi", "refusee"),
        ("integration.error", "envoi", "echouee"),
        ("document.processed", "traitement", "reussie"),
    ],
)
def test_category_and_result_come_from_the_real_action(action, cat, res):
    assert (labels.category(action), labels.result(action)) == (cat, res)


def test_description_names_the_element_and_hides_personal_details():
    e = SimpleNamespace(id=1, action="auth.login_failed", entity="user", entity_id=5,
                        details={"ip": "d5b362ee0a2c3526"})  # fmt: skip
    text = labels.describe(e, {("user", 5): "Randria Tiana"})
    assert text.startswith("Le compte « Randria Tiana »") and "d5b3" not in text
    assert labels.ip_of(e) == "d5b362ee0a2c3526"  # pseudonyme HMAC, jamais l'adresse réelle
