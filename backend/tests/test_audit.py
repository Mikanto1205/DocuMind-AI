from app.features.audit.service import _digest, normalize


def test_normalize_donne_ce_que_postgres_stocke():
    d = normalize({1: "a", "t": (1, 2), "x": {"n": 3}})
    assert d == {"1": "a", "t": [1, 2], "x": {"n": 3}}
    assert normalize(None) == {}


def test_hash_stable_apres_aller_retour_json():
    raw = {5: "x", "liste": (1, 2)}
    stocke = normalize(raw)
    assert _digest("p", "t", 1, "a", "e", 1, stocke) == _digest("p", "t", 1, "a", "e", 1, normalize(stocke))


def test_hash_depend_du_contenu_et_du_precedent():
    a = _digest("GENESIS", "t", 1, "a", "e", 1, {})
    assert a != _digest("GENESIS", "t", 1, "b", "e", 1, {})
    assert a != _digest("autre", "t", 1, "a", "e", 1, {})
