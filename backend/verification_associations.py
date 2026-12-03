import re
from pathlib import Path
import app.db_models, app.routers
from sqlalchemy import inspect, text
from app.core.database import engine

insp = inspect(engine)
OUT = []
def p(s=""):
    print(s); OUT.append(s)
def q(sql):
    with engine.connect() as cx:
        return cx.execute(text(sql)).fetchall()

tables = sorted(insp.get_table_names())
info = {}
for t in tables:
    cols = {c["name"]: c for c in insp.get_columns(t)}
    pk = tuple(insp.get_pk_constraint(t)["constrained_columns"])
    uq = {tuple(u["column_names"]) for u in insp.get_unique_constraints(t)}
    uq |= {tuple(i["column_names"]) for i in insp.get_indexes(t) if i.get("unique")}
    fks = insp.get_foreign_keys(t)
    info[t] = dict(cols=cols, pk=pk, uq=uq, fks=fks)

p("=" * 100); p("1. ASSOCIATIONS DÉDUITES DES CLÉS ÉTRANGÈRES (avec contrôle sur les données)"); p("=" * 100)
p("Lecture : enfant.colonne -> parent | côté parent | côté enfant | observé dans les données")
table_rows = []
for t in tables:
    d = info[t]
    for fk in d["fks"]:
        cc = tuple(fk["constrained_columns"]); ref = fk["referred_table"]; rc = fk["referred_columns"]
        if len(cc) != 1:
            p(f"  {t}{cc} -> {ref}{tuple(rc)} (clé composite : à examiner)"); continue
        c = cc[0]; r = rc[0]
        nullable = d["cols"][c]["nullable"]
        unique = (cc in d["uq"]) or (cc == d["pk"])
        parent_side = "0..1" if nullable else "1"
        child_side = "0..1" if unique else "0..*"
        obs = ""
        try:
            mx, nparents_with = q(f'select coalesce(max(n),0), count(*) from (select count(*) n from "{t}" where "{c}" is not null group by "{c}") x')[0]
            total_parents = q(f'select count(*) from "{ref}"')[0][0]
            nulls = q(f'select count(*) from "{t}" where "{c}" is null')[0][0]
            obs = f"max {mx} enfant(s) par parent ; {total_parents - nparents_with} parent(s) sur {total_parents} sans enfant ; {nulls} valeur(s) NULL"
        except Exception as e:
            obs = f"(non calculé : {str(e)[:60]})"
        p(f"  {t}.{c} -> {ref}.{r} | {ref}: {parent_side} | {t}: {child_side} | {obs}")
        table_rows.append((t, c, ref, parent_side, child_side))

p(); p("=" * 100); p("2. TABLES D'ASSOCIATION (relations * – *)"); p("=" * 100)
found = False
for t in tables:
    d = info[t]
    fkcols = [tuple(fk["constrained_columns"]) for fk in d["fks"] if tuple(fk["constrained_columns"]) != ("tenant_id",)]
    flat = {c for fc in fkcols for c in fc}
    if len(fkcols) >= 2:
        covered = (set(d["pk"]) >= flat) or any(set(u) >= flat for u in d["uq"])
        if covered:
            found = True
            parents = [fk["referred_table"] for fk in d["fks"] if tuple(fk["constrained_columns"]) != ("tenant_id",)]
            p(f"  {t} associe : {' <-> '.join(parents)}   (clé : {d['pk']}, unicité sur les deux clés étrangères)")
if not found: p("  (aucune)")

p(); p("=" * 100); p("3. RÉFÉRENCES SANS CLÉ ÉTRANGÈRE (colonnes *_id ou *_by)"); p("=" * 100)
for t in tables:
    d = info[t]
    fkc = {c for fk in d["fks"] for c in fk["constrained_columns"]}
    for name, col in d["cols"].items():
        if (name.endswith("_id") or name.endswith("_by") or name in ("doc_a", "doc_b")) and name not in fkc and name not in d["pk"]:
            p(f"  {t}.{name} ({col['type']}) : aucune clé étrangère")

p(); p("=" * 100); p("4. UNICITÉS COMPOSITES (contraintes d'association)"); p("=" * 100)
for t in tables:
    for u in sorted(info[t]["uq"], key=str):
        if len(u) > 1: p(f"  {t} : ({', '.join(str(x) for x in u)}) unique")

p(); p("=" * 100); p("5. TABLES SANS AUCUNE ASSOCIATION"); p("=" * 100)
referenced = {fk["referred_table"] for t in tables for fk in info[t]["fks"]}
for t in tables:
    if not info[t]["fks"] and t not in referenced: p(f"  {t}")

Path("verification_associations.txt").write_text("\n".join(OUT), encoding="utf-8")
p(); p("Rapport enregistré dans verification_associations.txt")