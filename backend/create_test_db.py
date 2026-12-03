from app.core.config import settings
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

url = make_url(settings.DATABASE_URL).set(database="postgres")
engine = create_engine(url, isolation_level="AUTOCOMMIT")

try:
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": "documind_v2"}
        ).first()

        if exists:
            print("La base documind_v2 existe déjà.")
        else:
            conn.exec_driver_sql(
                'CREATE DATABASE documind_v2 OWNER documind'
            )
            print("Base documind_v2 créée avec succès.")

finally:
    engine.dispose()
