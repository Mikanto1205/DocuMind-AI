"""Export fine-tuning : contrôle qualité, anonymisation, formats JSONL et compatibilité des plateformes."""

import json
from types import SimpleNamespace

import pytest

from app.features.quality import finetune as ft

TEXT = (
    "FACTURE N° F-2026-01 du 12/03/2026. Fournisseur : SARL Test. Contact : Jean Rakoto, "
    "jean.rakoto@example.test, +261 34 00 123 45. IBAN MG46 0000 5000 0100 0000 1234 567. "
    "Total HT 1 000 000, TVA 200 000, TTC 1 200 000."
)


def field(name, value, original=None, status="ok", i=0):
    return SimpleNamespace(id=i, name=name, value=value, original_value=value if original is None else original,
                           status=status)  # fmt: skip


def invoice(**over):
    values = {"fournisseur": "SARL Test", "numero_facture": "F-2026-01", "date_emission": "2026-03-12",
              "montant_ht": "1 000 000", "tva": "200 000", "montant_ttc": "1 200 000"}  # fmt: skip
    values.update(over)
    return [field(k, v, i=n) for n, (k, v) in enumerate(values.items()) if v is not None]


def doc(fields, text=TEXT, doc_type="facture"):
    return SimpleNamespace(uuid="u-1", filename="f.pdf", doc_type=doc_type, doc_type_label=None, language="fr",
                           ocr_text=text, fields=fields, validated_at=None, sha256="h")  # fmt: skip


def test_conforming_invoice_has_no_issue():
    assert ft._check(doc(invoice()), invoice()) == []


@pytest.mark.parametrize(
    ("over", "code"),
    [
        ({"numero_facture": None}, "incomplet"),
        ({"date_emission": "bientôt"}, "format"),
        ({"montant_ttc": "deux millions"}, "format"),
        ({"montant_ttc": "1 500 000"}, "incoherence"),
    ],
)
def test_invalid_or_incomplete_examples_are_detected(over, code):
    fields = invoice(**over)
    assert code in {i["code"] for i in ft._check(doc(fields), fields)}


def test_missing_text_and_unknown_type_are_detected():
    codes = {i["code"] for i in ft._check(doc(invoice(), text="", doc_type="autre"), invoice())}
    assert {"texte_absent", "type_inconnu"} <= codes


def render(fields, **c):
    crit = {**ft.default_criteria(), **c}
    ex = {"doc": doc(fields), "fields": fields, "validation": SimpleNamespace(user_id=4), "bank_removed": []}
    return ft._render(ex, crit)


def test_anonymisation_uses_the_same_tokens_in_text_and_answer():
    fields = invoice() + [field("nom", "Jean Rakoto", i=10), field("email", "jean.rakoto@example.test", i=11)]
    line, diff, tokens, _ = render(fields)
    user, answer = line["messages"][1]["content"], json.loads(line["messages"][2]["content"])
    assert "Jean Rakoto" not in user and "jean.rakoto@example.test" not in user and "+261 34" not in user
    assert answer["fields"]["nom"]["value"] == "[NOM_1]" and "[NOM_1]" in user
    assert answer["fields"]["email"]["value"] == "[EMAIL_1]" and "[EMAIL_1]" in user
    assert tokens["NOM"] == 1 and "MG46" not in user  # IBAN masqué dans le texte (exclusion bancaire)
    assert answer["fields"]["fournisseur"]["value"] == "SARL Test"  # donnée non personnelle conservée


def test_without_anonymisation_values_are_kept():
    line, *_ = render(invoice() + [field("nom", "Jean Rakoto", i=10)], anonymize=False, exclude_bank=False)
    assert "Jean Rakoto" in line["messages"][1]["content"] and "MG46" in line["messages"][1]["content"]


def test_diff_shows_ai_value_and_human_correction():
    fields = invoice()
    fields[5] = field("montant_ttc", "1 200 000", original="1 280 000", status="corrige", i=5)
    _, diff, _, _ = render(fields)
    row = next(x for x in diff if x["name"] == "montant_ttc")
    assert row == {"name": "montant_ttc", "type": "nombre", "ai": "1 280 000", "human": "1 200 000", "corrected": True}


def test_formats_follow_their_schema():
    chat, *_ = render(invoice(), format="chat")
    assert [m["role"] for m in chat["messages"]] == ["system", "user", "assistant"] and set(chat) == {"messages"}
    pc, *_ = render(invoice(), format="prompt_completion", target="together")
    assert set(pc) == {"prompt", "completion"} and json.loads(pc["completion"])["doc_type"] == "facture"
    ex, *_ = render(invoice(), format="extraction", target="huggingface", anonymize=False)
    f = next(x for x in ex["fields"] if x["name"] == "numero_facture")
    assert ex["text"][f["start"] : f["end"]] == "F-2026-01"
    assert ex["provenance"]["validated_by"] == "user:4"  # identifiant interne, aucun nom


@pytest.mark.parametrize(
    ("fmt", "target", "level"),
    [
        ("chat", "openai", "compatible"),
        ("chat", "mistral", "compatible"),
        ("prompt_completion", "openai", "incompatible"),
        ("prompt_completion", "huggingface", "compatible"),
        ("extraction", "openai", "incompatible"),
        ("chat", "groq", "a_verifier"),
        ("chat", "autre", "a_verifier"),
    ],
)
def test_platform_compatibility(fmt, target, level):
    assert ft.compatibility(fmt, target)["level"] == level


def test_every_format_target_pair_is_defined():
    for f in ft.FORMATS:
        for t in ft.TARGETS:
            assert ft.compatibility(f, t)["level"] in ("compatible", "a_verifier", "incompatible")


@pytest.mark.parametrize(
    ("name", "kind"),
    [("client", "NOM"), ("signataire", "NOM"), ("telephone_client", "TEL"), ("tel", "TEL"),
     ("email_fournisseur", "EMAIL"), ("fournisseur", None), ("nom_fournisseur", None), ("montant_ttc", None)],
)  # fmt: skip
def test_personal_fields_are_recognised_by_name(name, kind):
    assert ft.personal_kind(name) == kind
