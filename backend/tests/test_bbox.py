from app.features.extraction.pipeline import _find_bbox, _norm


def _words(tokens):
    return [{"t": t, "p": 1, "x0": i * 0.1, "y0": 0.1, "x1": i * 0.1 + 0.08, "y1": 0.15} for i, t in enumerate(tokens)]


def test_bbox_montant_avec_espaces():
    words = _words(["Montant", "TTC", ":", "1", "344", "000", "Ar"])
    box = _find_bbox("1344000", words, [_norm(w["t"]) for w in words])
    assert box is not None
    assert abs(box["x0"] - 0.3) < 1e-6 and abs(box["x1"] - 0.58) < 1e-6


def test_bbox_date_iso_vs_texte():
    words = _words(["Date", ":", "10/10/2025"])
    box = _find_bbox("2025-10-10", words, [_norm(w["t"]) for w in words])
    assert box is not None and abs(box["x0"] - 0.2) < 1e-6


def test_bbox_absent():
    words = _words(["Bonjour", "monde"])
    assert _find_bbox("1344000", words, [_norm(w["t"]) for w in words]) is None
