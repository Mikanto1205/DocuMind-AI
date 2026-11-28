"""Analyse des livraisons : statuts, sens du flux, délais, anomalies — uniquement à partir de ce que disent les documents."""

import datetime as dt
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.features.deliveries import service
from app.features.purchases.documents import Line, PurchaseDoc

TODAY = dt.date(2026, 11, 26)
_n = iter(range(1, 100_000))


def bl(supplier="Fournisseur A", client="Client B", values=None, text="", lines=(), kind="bon_livraison"):
    i = next(_n)
    return PurchaseDoc(id=i, uuid=f"u{i}", filename=f"bl{i}.pdf", kind=kind, status="valide", supplier=supplier,
                       supplier_nif=None, client=client, refs={"delivery": f"BL-{i}", "order": None}, date=None,
                       amount=None, currency=None, lines=list(lines), category="Autres", created_at=None, text=text,
                       values=values or {})  # fmt: skip


def test_complete_delivery_without_planned_date_is_delivered_and_never_late():
    x = service.read(bl(values={"date_de_livraison": "2026-11-20"}, lines=[Line("A", "Papier", 10, None, None, 10)]),
                     "bon_livraison", TODAY)  # fmt: skip
    assert (x.status, x.late_days, x.planned, x.explicit_actual) == ("livree", None, None, True)


def test_partial_delivery_and_overdue_remainder():
    text = "Réserve : une cartouche reste à livrer au plus tard le 24/11/2026."
    x = service.read(bl(values={"date_de_livraison": "2026-11-20"}, text=text,
                        lines=[Line("T", "Toner", 3, None, None, 2)]), "bon_livraison", TODAY)  # fmt: skip
    assert x.status == "partielle"
    assert x.remainder_due == dt.date(2026, 11, 24) and x.late_days == 2
    anomalies = service.anomalies_of([x], SimpleNamespace(anomalies=[]), TODAY)
    assert {a["type"] for a in anomalies} == {"retard", "reserve"}  # reliquat échu + réserve inscrite


def test_late_against_planned_date():
    x = service.read(
        bl(values={"date_prevue": "2026-11-10", "date_de_livraison": "2026-11-13"}), "bon_livraison", TODAY
    )
    assert (x.status, x.late_days) == ("en_retard", 3)


def test_damage_only_when_signalled():
    ok = service.read(
        bl(text="Marchandises reçues sans endommagement, emballages en bon état."), "bon_livraison", TODAY
    )
    ko = service.read(bl(text="Deux cartons endommagés à la réception."), "bon_livraison", TODAY)
    assert "endommage" not in ok.flags and "endommage" in ko.flags


def test_excess_quantity_is_an_anomaly():
    x = service.read(bl(lines=[Line("A", "Papier", 10, None, None, 12)]), "bon_livraison", TODAY)
    types = [a["type"] for a in service.anomalies_of([x], SimpleNamespace(anomalies=[]), TODAY)]
    assert types == ["livraison_excedentaire"]


def test_flow_is_outgoing_only_for_own_organisation(monkeypatch):
    monkeypatch.setattr(settings, "FINANCE_OWN_NAMES", "Ma Société")
    out = service.read(bl(supplier="MA SOCIETE", client="Client X"), "bon_livraison", TODAY)
    inc = service.read(bl(supplier="Autre SARL"), "bon_livraison", TODAY)
    assert (out.flow, out.party) == ("sortante", "Client X") and (inc.flow, inc.party) == ("entrante", "Autre SARL")


def test_address_read_as_supplier_falls_back_to_text_title():
    x = service.read(bl(supplier="12 rue des Entrepreneurs", text="Fournisseur\nABC SARL\n12 rue des Entrepreneurs"),
                     "bon_livraison", TODAY)  # fmt: skip
    assert x.party != "12 rue des Entrepreneurs"


def test_permissions():
    from app.core.deps import require_roles
    from app.features.deliveries.router import READ

    assert require_roles(*READ)(SimpleNamespace(role="auditeur")).role == "auditeur"
    with pytest.raises(HTTPException):
        require_roles(*READ)(SimpleNamespace(role="operateur"))


def test_reconciliation_counts_missing_pieces_only_for_types_in_use():
    def x(kind, chain, order=None):
        d = service.read(bl(kind=kind), kind, TODAY)
        d.doc.refs["order"] = order
        d.chain = set(chain)
        return d

    rows = [x("bon_livraison", {"bon_livraison", "preuve_livraison"}) for _ in range(9)]
    rows.append(x("bon_livraison", {"bon_livraison"}, order="BC-2026-001"))
    r = service.reconciliation(rows, {"bon_livraison", "preuve_livraison"}, SimpleNamespace(dossiers=[]))
    t = {k["key"]: k for k in r["types"]}
    assert (t["preuve_livraison"]["present"], t["preuve_livraison"]["missing"]) == (9, 1)
    assert t["lettre_voiture"]["missing"] is None  # jamais importé : non compté comme manquant
    assert (t["bon_commande"]["missing"], t["bon_commande"]["cited_not_imported"]) == (10, 1)
    assert r["complete"] == 0  # aucune livraison n'a sa commande importée


def test_on_time_rate_needs_planned_and_actual_dates():
    a = service.read(
        bl(values={"date_prevue": "2026-11-10", "date_de_livraison": "2026-11-09"}), "bon_livraison", TODAY
    )
    b = service.read(
        bl(values={"date_prevue": "2026-11-10", "date_de_livraison": "2026-11-12"}), "bon_livraison", TODAY
    )
    c = service.read(bl(values={"date_de_livraison": "2026-11-12"}), "bon_livraison", TODAY)
    assert service._on_time([a, b, c]) == 50.0 and service._on_time([c]) is None
