"""Conversations de l'assistant : titre, questions de suivi, historique transmis à l'IA (sans base de données)."""

from types import SimpleNamespace

from app.features.assistant.conversations import HISTORY, history, title_from
from app.features.assistant.service import is_follow_up


def _msg(role, text, engine=None):
    return SimpleNamespace(role=role, text=text, data={"engine": engine} if engine else None)


def test_title_is_first_question_on_one_line_cut_at_a_word():
    assert title_from("Combien de  factures\nce mois ?") == "Combien de factures ce mois ?"
    long = "Quel est le total des factures du fournisseur ABC Solutions " * 3
    title = title_from(long)
    assert len(title) <= 81 and title.endswith("…") and not title[:-1].endswith(" ")


def test_follow_up_is_a_short_question_after_another():
    assert is_follow_up("et ce trimestre ?", "Combien de factures ce mois ?")
    assert not is_follow_up("et ce trimestre ?", None)
    assert not is_follow_up("Quelles factures du fournisseur ABC n'ont pas de numéro de commande ?", "x")


def test_history_sends_only_questions_and_ai_written_answers():
    conv = SimpleNamespace(
        messages=[
            _msg("user", "Montre les CV"),
            _msg("ai", "Documents les plus proches : #1 CV_Jean_Dupont.pdf", engine="recherche seule"),
            _msg("user", "Combien de factures ce mois ?"),
            _msg("ai", "2 factures ce mois [#1].", engine="groq"),
        ]
    )
    turns, previous = history(conv)
    assert previous == "Combien de factures ce mois ?"
    # La réponse « recherche seule » (qui peut citer un CV gardé en local) ne part jamais vers l'IA
    assert all("CV_Jean_Dupont" not in t["text"] for t in turns)
    assert {"role": "ai", "text": "2 factures ce mois [#1]."} in turns
    assert len(turns) <= HISTORY


def test_no_conversation_no_history():
    assert history(None) == ([], None)


def _conv(messages):
    import datetime as dt

    now = dt.datetime(2026, 11, 14, 9, 30, tzinfo=dt.UTC)
    msgs = [SimpleNamespace(role=r, text=t, data=None, created_at=now) for r, t in messages]
    return SimpleNamespace(title="Factures <test>", updated_at=now, messages=msgs)


def test_preview_keeps_source_references_and_drops_markdown():
    from app.features.assistant.conversations import _preview

    m = SimpleNamespace(text="## Résultat\n- **2 factures** [#1]\n| a | b |\n|---|---|", role="ai")
    preview = _preview(m)
    assert "[#1]" in preview and "**" not in preview and "##" not in preview and "|" not in preview


def test_export_escapes_html_and_renders_lists_and_tables():
    from app.features.assistant.conversations import _message_html

    out = _message_html("Voici :\n- <script>x</script>\n- **gras**\n\n| Doc | TTC |\n|---|---|\n| A | 120 |")
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "<ul>" in out and "<b>gras</b>" in out and "<table>" in out and "<td>120</td>" in out


def test_export_pdf_and_markdown():
    from app.features.assistant.conversations import export_markdown, export_pdf

    conv = _conv([("user", "Combien de factures ?"), ("ai", "2 factures [#1].")])
    docs = [{"filename": "facture.png"}]
    assert export_pdf(conv, docs)[:4] == b"%PDF"
    md = export_markdown(conv, docs)
    assert md.startswith("# Factures <test>") and "- facture.png" in md and "2 factures [#1]." in md
