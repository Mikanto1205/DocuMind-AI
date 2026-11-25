"""Mapping ERP : validation des correspondances, transformation des données, connecteurs Odoo et Dolibarr."""

from types import SimpleNamespace

import pytest

from app.features.extraction.aliases import ALL
from app.features.integrations import connection, dolibarr, erp_schemas, odoo
from app.features.integrations import transform as tf


def rows(erp, **sources):
    return tf.normalize_rows(erp, [{"target": t.replace("__", "."), "source": s} for t, s in sources.items()])


def doc(**fields):
    return SimpleNamespace(
        uuid="u-1", doc_type="facture", fields=[SimpleNamespace(name=k, value=v) for k, v in fields.items()]
    )


ODOO_OK = {"partner_id": "fournisseur", "ref": "numero_facture", "invoice_date": "date_emission",
           "line__price_unit": "montant_ht"}  # fmt: skip


def test_odoo_mapping_requires_the_connector_mandatory_fields():
    errors, _ = tf.check_rows("odoo", rows("odoo", partner_id="fournisseur"), ALL)
    assert any("« ref »" in e for e in errors) and any("line.price_unit" in e for e in errors)
    assert tf.check_rows("odoo", rows("odoo", **ODOO_OK), ALL) == ([], [])


def test_unknown_target_duplicate_and_unknown_source_are_errors():
    r = rows("odoo", **ODOO_OK) + rows("odoo", amount_total="montant_ttc")
    assert any("amount_total" in e and "pris en charge" in e for e in tf.check_rows("odoo", r, ALL)[0])
    dup = tf.normalize_rows("generique", [{"target": "a", "source": "tva"}, {"target": "a", "source": "tva"}])
    assert any("double" in e for e in tf.check_rows("generique", dup, ALL)[0])
    bad = tf.normalize_rows("generique", [{"target": "total", "source": "champ_qui_n_existe_pas"}])
    assert any("source inconnu" in e for e in tf.check_rows("generique", bad, ALL)[0])


def test_doubtful_associations_are_warned():
    r = tf.normalize_rows("generique", [{"target": "iban", "source": "montant", "type": "texte"}])
    assert any("correspond normalement à « iban »" in w for w in tf.check_rows("generique", r, ALL)[1])
    r = tf.normalize_rows("generique", [{"target": "total", "source": "fournisseur", "type": "nombre"}])
    assert tf.check_rows("generique", r, ALL)[1]


def test_transform_converts_types_and_reports_missing_required_fields():
    out = tf.transform(
        doc(fournisseur="SARL Test", numero_facture="F-1", date_emission="12/03/2026", montant_ht="1 250 000 Ar",
            devise="Ar"),  # fmt: skip
        rows("odoo", **ODOO_OK, currency_id="devise", invoice_date_due="echeance"),
    )
    assert out["values"] == {"partner_id": "SARL Test", "ref": "F-1", "invoice_date": "2026-03-12",
                             "line.price_unit": 1250000, "currency_id": "MGA"}  # fmt: skip
    assert out["errors"] == []  # échéance absente mais facultative : simplement omise
    out = tf.transform(doc(fournisseur="X", date_emission="pas une date"), rows("odoo", **ODOO_OK))
    messages = {e["target"]: e["message"] for e in out["errors"]}
    assert "date" in messages["invoice_date"] and "obligatoire" in messages["ref"]
    assert set(out["missing"]) == {"ref", "line.price_unit"}


@pytest.mark.parametrize(("raw", "code"), [("Ar", "MGA"), ("€", "EUR"), ("usd", "USD"), ("EUR", "EUR")])
def test_currency_normalisation(raw, code):
    assert tf.convert(raw, "devise") == code


def test_currency_rejected():
    with pytest.raises(ValueError):
        tf.convert("monnaie locale", "devise")


def fake_odoo(partners=(7,), taxes=(3,), total=1500000.0, currency=(2,)):
    calls = []

    def call(model, method, args, kw=None):
        calls.append((model, method, args))
        if model == "res.partner":
            return list(partners)
        if model == "res.currency":
            return list(currency)
        if model == "account.tax":
            return list(taxes)
        if (model, method) == ("account.move", "create"):
            return 42
        if (model, method) == ("account.move", "read"):
            return [{"name": "BILL/1", "amount_total": total}]
        raise AssertionError(model)

    return call, calls


def test_odoo_invoice_is_created_with_a_line_and_the_matching_purchase_tax():
    call, calls = fake_odoo()
    v = {"partner_id": "SARL Test", "ref": "F-1", "invoice_date": "2026-03-12", "currency_id": "MGA",
         "line.price_unit": 1250000, "line.tax_amount": 250000, "control.amount_total": 1500000}  # fmt: skip
    out = odoo._create_invoice(call, v)
    created = next(a for m, meth, a in calls if meth == "create")[0]
    assert created["move_type"] == "in_invoice" and created["partner_id"] == 7 and created["currency_id"] == 2
    assert "amount_total" not in created  # calculé par Odoo, jamais écrit
    line = created["invoice_line_ids"][0][2]
    assert line["price_unit"] == 1250000 and line["tax_ids"] == [(6, 0, [3])]
    tax_domain = next(a for m, meth, a in calls if m == "account.tax")[0]
    assert ["amount", "=", 20.0] in tax_domain
    assert out == {"ok": True, "erp": "odoo", "erp_id": 42, "amount_total": 1500000.0, "warnings": []}


def test_odoo_reports_unknown_supplier_and_total_mismatch():
    call, _ = fake_odoo(partners=())
    with pytest.raises(odoo.OdooError, match="Fournisseur introuvable"):
        odoo._create_invoice(call, {"partner_id": "Inconnu", "line.price_unit": 10})
    call, _ = fake_odoo(taxes=(), total=100.0)
    out = odoo._create_invoice(call, {"partner_id": "A", "line.price_unit": 100, "line.tax_amount": 20,
                                      "control.amount_total": 120})  # fmt: skip
    assert len(out["warnings"]) == 2  # pas de taxe à 20 % + total différent


def test_dolibarr_dates_are_unix_timestamps():
    assert dolibarr._ts("2026-03-12") == 1773316800
    assert dolibarr._ts(None) is None


def test_connection_never_exposes_the_secret(monkeypatch):
    monkeypatch.setattr(connection, "_decrypt", lambda v: "mot-de-passe-odoo")
    integ = SimpleNamespace(kind="odoo", url=None, secret_enc="x", last_test_at=None, last_test_ok=None,
                            last_test_error=None,
                            config={"url": "https://erp.example.com", "database": "prod", "login": "api"})  # fmt: skip
    pub = connection.public(integ)
    assert pub["has_secret"] and pub["missing"] == [] and "mot-de-passe-odoo" not in str(pub)


def test_local_erp_address_follows_the_setting(monkeypatch):
    from app.core.config import settings
    from app.core.outbound import UnsafeUrl

    monkeypatch.setattr(settings, "ERP_ALLOW_LOCAL", True)
    assert connection.check_url("http://localhost:8069/") == "http://localhost:8069"
    monkeypatch.setattr(settings, "ERP_ALLOW_LOCAL", False)
    with pytest.raises(UnsafeUrl):
        connection.check_url("http://127.0.0.1:8069")


def test_every_connector_field_has_a_known_type():
    for erp in erp_schemas.ERPS:
        assert all(f["type"] in erp_schemas.TYPES for f in erp_schemas.schema(erp).values())
