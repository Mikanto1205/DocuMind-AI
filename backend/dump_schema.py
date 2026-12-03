"""Exporte la structure reelle de la base (tables, colonnes, cles, index) dans schema_bdd.txt.

Usage (depuis le dossier backend) :
    .\\venv\\Scripts\\python.exe dump_schema.py
"""

from sqlalchemy import inspect, text

OUT = "schema_bdd.txt"


def _type_name(col, dialect):
    try:
        return col["type"].compile(dialect=dialect)
    except Exception:
        return repr(col["type"])


def dump(engine, write):
    insp = inspect(engine)
    tables = sorted(insp.get_table_names())
    write("TABLES : %d" % len(tables))
    write("MOTEUR : %s" % engine.dialect.name)
    try:
        with engine.connect() as cn:
            rows = cn.execute(text("select extname, extversion from pg_extension order by 1")).all()
        write("EXTENSIONS : " + ", ".join("%s %s" % (r[0], r[1]) for r in rows))
    except Exception as exc:
        write("EXTENSIONS : non disponible (%s)" % type(exc).__name__)

    for t in tables:
        write("")
        write("=" * 80)
        try:
            with engine.connect() as cn:
                n = cn.execute(text('select count(*) from "%s"' % t)).scalar()
        except Exception:
            n = "?"
        write("TABLE %s  (%s ligne(s))" % (t, n))
        pk = insp.get_pk_constraint(t).get("constrained_columns", []) or []
        fk_by_col = {}
        for fk in insp.get_foreign_keys(t):
            for c, rc in zip(fk["constrained_columns"], fk["referred_columns"]):
                fk_by_col[c] = "%s.%s" % (fk["referred_table"], rc)
        write("  colonnes : nom | type | NULL | defaut | PK | FK")
        for col in insp.get_columns(t):
            name = col["name"]
            write("    %s | %s | %s | %s | %s | %s" % (
                name,
                _type_name(col, engine.dialect),
                "NULL" if col.get("nullable", True) else "NOT NULL",
                col.get("default") if col.get("default") is not None else "-",
                "PK" if name in pk else "-",
                fk_by_col.get(name, "-"),
            ))
        uniques = insp.get_unique_constraints(t)
        if uniques:
            write("  unicites :")
            for u in uniques:
                write("    %s : (%s)" % (u.get("name"), ", ".join(u["column_names"])))
        idx = insp.get_indexes(t)
        if idx:
            write("  index :")
            for i in idx:
                write("    %s : (%s)%s" % (i["name"], ", ".join(str(c) for c in i["column_names"]),
                                        " UNIQUE" if i.get("unique") else ""))


def main():
    from app import db_models  # noqa: F401
    from app.core.database import engine

    lines = []
    dump(engine, lines.append)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:4]))
    print("Rapport enregistre dans " + OUT)


if __name__ == "__main__":
    main()