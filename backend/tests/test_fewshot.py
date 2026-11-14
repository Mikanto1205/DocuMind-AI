from app.features.documents.models import Document, ExtractionField
from app.features.extraction.fewshot import _excerpt, _values


def test_excerpt_garde_les_lignes_sources_et_exclut_iban():
    d = Document(
        doc_type="facture",
        ocr_text="FACTURE N° FA-1\nACME Madagascar\nDate : 10/10/2025\nMontant TTC : 1 344 000 Ar",
        fields=[
            ExtractionField(name="fournisseur", value="ACME Madagascar", status="corrige"),
            ExtractionField(name="date_emission", value="2025-10-10", status="ok"),
            ExtractionField(name="montant_ttc", value="1344000", status="ok"),
            ExtractionField(name="iban", value="GB82WEST12345698765432", status="ok"),
        ],
    )
    values = _values(d)
    assert "iban" not in values
    text, kept = _excerpt(d, values)
    assert "1 344 000" in text and "10/10/2025" in text
    assert set(kept) == {"fournisseur", "date_emission", "montant_ttc"}
