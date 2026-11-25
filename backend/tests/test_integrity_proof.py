"""Preuve d'inclusion : un chemin valide aboutit à la racine, une entrée altérée non (cas « preuve invalide »)."""

from app.features.audit import seal


def _leaves(n):
    return [seal.leaf({"id": i, "action": "doc.test", "details": {"n": i}}) for i in range(1, n + 1)]


def test_valid_proof_reaches_the_root_for_every_entry():
    leaves = _leaves(7)  # nombre impair : duplication du dernier nœud à chaque niveau
    r = seal.root(leaves)
    assert all(seal.verify_proof(leaves[i], seal.proof(leaves, i), r) for i in range(7))


def test_altered_entry_gives_an_invalid_proof():
    leaves = _leaves(8)
    r = seal.root(leaves)
    path = seal.proof(leaves, 3)
    altered = seal.leaf({"id": 4, "action": "doc.test", "details": {"n": 999}})
    assert not seal.verify_proof(altered, path, r)
