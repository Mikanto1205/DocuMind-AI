"""Recherche hybride : fusion des passages lexicaux et vectoriels par rang réciproque (RRF), sans doublon.

RRF : score = Σ 1 / (60 + rang) sur chaque liste où le passage apparaît. Un passage trouvé par les deux
méthodes remonte ; aucun des deux scores (ts_rank, cosinus) n'a à être comparé à l'autre. Deux passages du même
document qui se chevauchent (moins de 700 caractères d'écart) sont fusionnés."""

RRF_K = 60
OVERLAP = 700


def _same(a: dict, b: dict) -> bool:
    if a["doc_id"] != b["doc_id"]:
        return False
    if a.get("start") is None or b.get("start") is None:
        return a.get("start") is None and b.get("start") is None
    return abs(a["start"] - b["start"]) < OVERLAP


def fuse(lexical: list[dict], vector: list[dict], limit: int = 8) -> list[dict]:
    """lexical : résultats de lexical.search ; vector : résultats de embeddings.vector_passages."""
    merged: list[dict] = []

    def add(item: dict, method: str, rank: int, raw: float) -> None:
        for m in merged:
            if _same(m, item):
                m["rrf"] += 1 / (RRF_K + rank)
                m["methods"].add(method)
                m["scores"][method] = max(m["scores"].get(method, 0.0), raw)
                if m.get("page") is None and item.get("page") is not None:
                    m["page"] = item["page"]
                return
        merged.append({**item, "rrf": 1 / (RRF_K + rank), "methods": {method}, "scores": {method: raw}})

    for rank, h in enumerate(lexical, 1):
        add({"doc_id": h["doc"].id, "page": h["page"], "start": h["start"], "text": h["excerpt"],
             "matched": h["matched"]}, "lexicale", rank, h["score"])  # fmt: skip
    for rank, p in enumerate(vector, 1):
        add({"doc_id": p["doc_id"], "page": p["page"], "start": p["start"], "text": p["text"], "matched": []},
            "vectorielle", rank, p["score"])  # fmt: skip
    merged.sort(key=lambda m: -m["rrf"])
    for m in merged:
        m["methods"] = sorted(m["methods"])
        m["rrf"] = round(m["rrf"], 5)
    return merged[:limit]
