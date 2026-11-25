import hashlib

from PIL import Image, ImageDraw

from app.features.audit import seal as audit_seal
from app.features.extraction import aliases as alias_service
from app.features.extraction.aliases import ALL
from app.features.extraction.ocr import _prepare
from app.features.integrations import erp_schemas
from app.features.integrations import transform as tf
from app.features.quality.service import same


def test_merkle_preuve_inclusion():
    leaves = [hashlib.sha256(bytes([i])).digest() for i in range(7)]
    r = audit_seal.root(leaves)
    for i in range(7):
        assert audit_seal.verify_proof(leaves[i], audit_seal.proof(leaves, i), r)
    assert not audit_seal.verify_proof(leaves[0], audit_seal.proof(leaves, 1), r)


def test_merkle_detecte_modification():
    d = {
        "id": 1,
        "user_id": None,
        "action": "a",
        "entity": "e",
        "entity_id": 1,
        "details": {"x": 1},
        "ts": "t",
        "prev_hash": "0",
        "hash": "h",
    }
    assert audit_seal.leaf(d) != audit_seal.leaf({**d, "details": {"x": 2}})


def test_alias_builtin(monkeypatch):
    monkeypatch.setattr(alias_service, "_learned", lambda: {})
    out = alias_service.apply(
        "facture", {"total_ttc": {"value": "1"}, "Supplier": {"value": "A"}, "iban": {"value": "X"}}
    )
    assert set(out) == {"montant_ttc", "fournisseur", "iban"}


def test_comparaison_champs():
    assert same("date_emission", "2025-10-10", "10/10/2025")
    assert same("montant_ttc", "1344000", "1 344 000")
    assert same("numero_facture", "FA-2025-001", "fa 2025 001")
    assert not same("montant_ttc", "1344000", "")


def test_modeles_erp_fournis_sont_valides():
    for spec in erp_schemas.BUILTIN.values():
        rows = tf.normalize_rows(spec["erp"], spec["rows"]())
        assert {r["source"] for r in rows if r["source"]} <= ALL
        assert tf.check_rows(spec["erp"], rows, ALL) == ([], [])


def _page(angle: float) -> Image.Image:
    img = Image.new("L", (1000, 1300), 255)
    d = ImageDraw.Draw(img)
    for y in range(100, 1200, 40):
        d.rectangle([80, y, 920, y + 8], fill=0)
    return img.rotate(angle, expand=True, fillcolor=255)


def test_redressement():
    assert _prepare(_page(4))[1] is True
    assert _prepare(_page(0))[1] is False
