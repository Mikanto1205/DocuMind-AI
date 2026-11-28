"""Migrations idempotentes exécutées à chaque démarrage (pas d'Alembic).
Chaque instruction doit pouvoir être rejouée sans effet de bord."""

import logging

from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine

log = logging.getLogger("documind.migrate")

DEFAULT_TENANT_NAME = "DocuMind Default"
_DEFAULT = "(SELECT id FROM tenants WHERE slug = :slug)"
PUBLIC_ID_TABLES = (
    "users",
    "documents",
    "extraction_fields",
    "validation_events",
    "document_comments",
    "business_rules",
    "anomalies",
    "integrations",
    "notifications",
    "reference_cases",
    "reference_runs",
    "field_aliases",
    "document_lines",
    "assistant_conversations",
)

STATEMENTS = [
    # ─── Multi-tenant ───
    """CREATE TABLE IF NOT EXISTS tenants (
        id SERIAL PRIMARY KEY,
        name VARCHAR(120) UNIQUE NOT NULL,
        slug VARCHAR(60) UNIQUE NOT NULL,
        is_active BOOLEAN NOT NULL DEFAULT TRUE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )""",
    "UPDATE tenants SET is_active = TRUE WHERE is_active IS NULL",
    "UPDATE tenants SET created_at = NOW() WHERE created_at IS NULL",
    # Tenant par défaut (le même que seed.py, jamais un second tenant « démo » orphelin)
    "INSERT INTO tenants (name, slug, is_active, created_at) "
    "SELECT CAST(:name AS VARCHAR), CAST(:slug AS VARCHAR), TRUE, NOW() "
    "WHERE NOT EXISTS (SELECT 1 FROM tenants WHERE slug = CAST(:slug AS VARCHAR))",
    # Colonnes tenant_id des tables historiques
    *[
        f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS tenant_id INTEGER REFERENCES tenants(id)"
        for t in (
            "users",
            "documents",
            "extraction_fields",
            "validation_events",
            "document_comments",
            "business_rules",
            "anomalies",
            "integrations",
            "audit_logs",
            "reference_cases",
            "reference_runs",
            "field_aliases",
            "document_embeddings",
        )
    ],
    *[
        f"UPDATE {t} SET tenant_id = {_DEFAULT} WHERE tenant_id IS NULL"
        for t in (
            "users",
            "documents",
            "extraction_fields",
            "validation_events",
            "document_comments",
            "business_rules",
            "anomalies",
            "integrations",
        )
    ],
    # Tables de la qualité : le tenant se déduit du document ou de l'auteur
    "UPDATE reference_cases r SET tenant_id = d.tenant_id FROM documents d "
    "WHERE r.document_id = d.id AND r.tenant_id IS NULL",
    "UPDATE document_embeddings e SET tenant_id = d.tenant_id FROM documents d "
    "WHERE e.document_id = d.id AND e.tenant_id IS NULL",
    "UPDATE reference_runs r SET tenant_id = u.tenant_id FROM users u "
    "WHERE r.created_by = u.id AND r.tenant_id IS NULL",
    f"UPDATE reference_runs SET tenant_id = {_DEFAULT} WHERE tenant_id IS NULL",
    f"UPDATE field_aliases SET tenant_id = {_DEFAULT} WHERE tenant_id IS NULL",
    # Alias : unicité par tenant (et non plus globale)
    "DROP INDEX IF EXISTS ix_field_aliases_alias",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_field_aliases_tenant_alias ON field_aliases (tenant_id, alias)",
    # Index
    "CREATE INDEX IF NOT EXISTS ix_users_tenant ON users (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_documents_tenant ON documents (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_anomalies_tenant ON anomalies (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_audit_logs_tenant ON audit_logs (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_reference_cases_tenant ON reference_cases (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_reference_runs_tenant ON reference_runs (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_document_embeddings_tenant ON document_embeddings (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_users_email_lower ON users (lower(email))",
    # Colonnes ajoutées au fil des versions
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS stage VARCHAR(20)",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS assigned_to INTEGER",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS escalated BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS fraud_score INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE extraction_fields ADD COLUMN IF NOT EXISTS bbox JSON",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS mapping JSON",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS auto_send BOOLEAN NOT NULL DEFAULT FALSE",
    "CREATE INDEX IF NOT EXISTS ix_documents_status_type ON documents (status, doc_type)",
    "CREATE INDEX IF NOT EXISTS ix_documents_validated_at ON documents (validated_at)",
    # ─── Notifications + scores de confiance ───
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS fraud_score_prev INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS confidence_score FLOAT NOT NULL DEFAULT 1.0",
    "CREATE INDEX IF NOT EXISTS ix_documents_confidence_score ON documents (confidence_score)",
    """CREATE TABLE IF NOT EXISTS notifications (
        id SERIAL PRIMARY KEY,
        tenant_id INTEGER NOT NULL REFERENCES tenants(id),
        user_id INTEGER REFERENCES users(id),
        document_id INTEGER REFERENCES documents(id) ON DELETE CASCADE,
        kind VARCHAR(40) NOT NULL,
        title VARCHAR(200) NOT NULL,
        message TEXT NOT NULL,
        severity VARCHAR(10) NOT NULL DEFAULT 'info',
        payload JSONB,
        read_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )""",
    "CREATE INDEX IF NOT EXISTS ix_notifications_tenant  ON notifications (tenant_id)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_user    ON notifications (user_id)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_doc     ON notifications (document_id)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_kind    ON notifications (kind)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_created ON notifications (created_at)",
    # ─── Notifications centralisées : type, catégorie, priorité, lien, déduplication, audience par rôle ───
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS type VARCHAR(10) NOT NULL DEFAULT 'alerte'",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS category VARCHAR(20)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS priority VARCHAR(10) NOT NULL DEFAULT 'info'",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS link VARCHAR(300)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS dedup_key VARCHAR(200)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS audience VARCHAR(80)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
    "CREATE INDEX IF NOT EXISTS ix_notifications_category ON notifications (category)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_notifications_dedup ON notifications (tenant_id, dedup_key)",
    # ─── Règles métier : origine (manuelle / suggestion acceptée) ; suggestions en table rule_suggestions ───
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS origin VARCHAR(12) NOT NULL DEFAULT 'manuelle'",
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS suggestion_id INTEGER",
    "ALTER TABLE rule_suggestions ADD COLUMN IF NOT EXISTS document_ids JSON",
    # Règles déjà créées depuis une suggestion de l'Apprentissage (tracées dans le journal d'audit, lu seulement)
    "UPDATE business_rules SET origin = 'suggestion' WHERE origin = 'manuelle' AND id IN (SELECT entity_id "
    "FROM audit_logs WHERE action = 'rule.create' AND entity = 'rule' AND details->>'origine' = 'suggestion')",
    # Notifications créées avant la centralisation : événements système, catégorie et priorité déduites
    "UPDATE notifications SET type = 'evenement', category = CASE WHEN kind = 'apprentissage' THEN 'qualite' "
    "ELSE 'documents' END, priority = CASE WHEN severity = 'haute' THEN 'elevee' ELSE 'info' END "
    "WHERE category IS NULL",
    # ─── Types de documents ouverts (reconnus par l'IA au-delà des types connus) ───
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS doc_type_label VARCHAR(120)",
    # Élargissement de doc_type à 60 caractères, seulement s'il est plus court (pas de verrou inutile au démarrage)
    *[
        f"""DO $$ BEGIN
        IF (SELECT character_maximum_length FROM information_schema.columns
            WHERE table_name = '{t}' AND column_name = 'doc_type') < 60 THEN
          ALTER TABLE {t} ALTER COLUMN doc_type TYPE VARCHAR(60);
        END IF;
      END $$"""
        for t in ("documents", "business_rules", "reference_cases")
    ],
    # ─── Identifiants publics (UUID) : seuls exposés par l'API ; l'entier id reste la clé interne ───
    # (audit_logs et audit_seals gardent leur numéro : il fait partie des données signées)
    *[
        sql
        for t in PUBLIC_ID_TABLES
        for sql in (
            f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS uuid UUID NOT NULL DEFAULT gen_random_uuid()",
            f"CREATE UNIQUE INDEX IF NOT EXISTS ix_{t}_uuid ON {t} (uuid)",
        )
    ],
    # ─── Résolution des anomalies : qui, quand, pourquoi (réouverture possible) ───
    "ALTER TABLE anomalies ADD COLUMN IF NOT EXISTS resolved_by INTEGER REFERENCES users(id)",
    "ALTER TABLE anomalies ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ",
    "ALTER TABLE anomalies ADD COLUMN IF NOT EXISTS resolution_note TEXT",
    # Données structurées de l'extraction (vides pour les documents traités avant leur ajout)
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS structured JSON",
    # ─── Historique des envois vers les systèmes cibles : reprise unique des envois antérieurs ───
    # (réussis : historique des documents ; échecs automatiques : journal d'audit). Table créée par create_all.
    """INSERT INTO integration_deliveries (uuid, tenant_id, integration_id, document_id, user_id, auto, ok, error,
                                           created_at)
    SELECT gen_random_uuid(), x.tenant_id, i.id, x.document_id, x.user_id, x.auto, x.ok, x.error, x.created_at
    FROM (
        SELECT e.tenant_id, e.document_id, e.user_id, COALESCE((e.details->>'auto')::boolean, FALSE) AS auto,
               TRUE AS ok, NULL AS error, e.created_at, unnest(string_to_array(e.details->>'cible', ', ')) AS cible
        FROM validation_events e WHERE e.action = 'integration'
        UNION ALL
        SELECT a.tenant_id, a.entity_id, NULL, TRUE, FALSE, a.details->>'erreur', a.ts::timestamptz, a.details->>'cible'
        FROM audit_logs a
        WHERE a.action = 'integration.error' AND EXISTS (SELECT 1 FROM documents d WHERE d.id = a.entity_id)
    ) x
    JOIN integrations i ON i.tenant_id = x.tenant_id AND i.name = x.cible
    WHERE NOT EXISTS (SELECT 1 FROM integration_deliveries)""",
    # ─── Gestion des conversations de l'assistant : épinglage, archivage, partage en lecture seule ───
    "ALTER TABLE assistant_conversations ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE assistant_conversations ADD COLUMN IF NOT EXISTS archived_at TIMESTAMPTZ",
    "ALTER TABLE assistant_conversations ADD COLUMN IF NOT EXISTS shared BOOLEAN NOT NULL DEFAULT FALSE",
    # Documents cités par les réponses déjà enregistrées : rattachés une fois à leur conversation (idempotent)
    """INSERT INTO assistant_conversation_documents (conversation_id, document_id, tenant_id, origin, added_at)
    SELECT m.conversation_id, d.id, m.tenant_id, 'cite', MIN(m.created_at)
    FROM assistant_messages m
    CROSS JOIN LATERAL json_array_elements(
        CASE WHEN json_typeof(m.data->'sources') = 'array' THEN m.data->'sources' ELSE '[]'::json END
    ) AS s
    JOIN documents d ON d.tenant_id = m.tenant_id AND d.uuid::text = s->>'id'
    WHERE m.role = 'ai' AND m.data IS NOT NULL
    GROUP BY m.conversation_id, d.id, m.tenant_id
    ON CONFLICT DO NOTHING""",
    # ─── Règles métier : description, catégorie, dates de création et de modification ───
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS description TEXT",
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS category VARCHAR(20)",
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ",
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
    "ALTER TABLE business_rules ADD COLUMN IF NOT EXISTS updated_by INTEGER",
    # Catégorie des règles existantes, déduite une fois de leur condition (modifiable ensuite)
    """UPDATE business_rules SET category = CASE
        WHEN operator IN ('required', 'empty') THEN 'validation'
        WHEN operator = 'regex' THEN 'format'
        WHEN field ~ '(date|echeance)' THEN 'dates'
        WHEN field ~ '(montant|tva|total|solde|prix|quantite)' THEN 'finance'
        ELSE 'conformite' END
    WHERE category IS NULL""",
    # Dates réelles reprises du journal d'audit (lecture seule) ; sans trace, elles restent inconnues
    """UPDATE business_rules b
    SET created_at = COALESCE(b.created_at, a.created_ts), updated_at = COALESCE(b.updated_at, a.last_ts)
    FROM (SELECT tenant_id, entity_id,
                 MIN(ts::timestamptz) FILTER (WHERE action = 'rule.create') AS created_ts,
                 MAX(ts::timestamptz) AS last_ts
          FROM audit_logs WHERE entity = 'rule' AND action LIKE 'rule.%' GROUP BY tenant_id, entity_id) a
    WHERE a.tenant_id = b.tenant_id AND a.entity_id = b.id AND (b.created_at IS NULL OR b.updated_at IS NULL)""",
    # ─── Évaluations : version du prompt évaluée et décision d'adoption (table ai_configurations : create_all) ───
    "ALTER TABLE reference_runs ADD COLUMN IF NOT EXISTS prompt_version VARCHAR(20)",
    "ALTER TABLE reference_runs ADD COLUMN IF NOT EXISTS decision VARCHAR(10)",
    "ALTER TABLE reference_runs ADD COLUMN IF NOT EXISTS decided_by INTEGER",
    "ALTER TABLE reference_runs ADD COLUMN IF NOT EXISTS decided_at TIMESTAMPTZ",
    "ALTER TABLE reference_runs ADD COLUMN IF NOT EXISTS decision_note TEXT",
    # ─── Harmonisation des champs : statut, traçabilité des décisions, origine des champs harmonisés ───
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS status VARCHAR(12) NOT NULL DEFAULT 'validee'",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS source VARCHAR(12) NOT NULL DEFAULT 'manuel'",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS doc_type VARCHAR(40)",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS confidence DOUBLE PRECISION",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS occurrences INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS created_by INTEGER",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS decided_by INTEGER",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS decided_at TIMESTAMPTZ",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS note TEXT",
    "ALTER TABLE field_aliases ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ",
    "CREATE INDEX IF NOT EXISTS ix_field_aliases_status ON field_aliases (status)",
    "ALTER TABLE extraction_fields ADD COLUMN IF NOT EXISTS source_name VARCHAR(80)",
    "ALTER TABLE extraction_fields ADD COLUMN IF NOT EXISTS alias_rule_id INTEGER",
    "CREATE INDEX IF NOT EXISTS ix_extraction_fields_alias_rule_id ON extraction_fields (alias_rule_id)",
    # ─── Modèles ERP (table erp_templates : create_all) et mapping propre à chaque intégration ───
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS mapping_rows JSON",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS template_id INTEGER "
    "REFERENCES erp_templates(id) ON DELETE SET NULL",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS template_version INTEGER",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS template_snapshot JSON",
    # ─── Assistant : repères de page des documents et des fragments (table document_index_states : create_all) ───
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS page_starts JSON",
    "ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS page INTEGER",
    "ALTER TABLE document_chunks ADD COLUMN IF NOT EXISTS start_offset INTEGER",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS mapping_updated_at TIMESTAMPTZ",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS mapping_updated_by INTEGER",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS config JSON",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS secret_enc TEXT",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS last_test_at TIMESTAMPTZ",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS last_test_ok BOOLEAN",
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS last_test_error TEXT",
    # Historique des envois : identifiant créé dans l'ERP, renvoi volontaire (protection contre les doublons)
    "ALTER TABLE integration_deliveries ADD COLUMN IF NOT EXISTS erp_id VARCHAR(100)",
    # Types de documents autorisés par intégration. Intégrations existantes (une seule fois : doc_types NULL) :
    # type du modèle associé ; sinon « facture » si le mapping lit le numéro de facture ; sinon aucun type
    # (l'administrateur choisit). Aucune autorisation générale n'est attribuée.
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS doc_types JSON",
    "UPDATE integrations i SET doc_types = json_build_array(t.doc_type) FROM erp_templates t "
    "WHERE i.template_id = t.id AND i.doc_types IS NULL AND t.doc_type IS NOT NULL",
    "UPDATE integrations SET doc_types = '[\"facture\"]'::json WHERE doc_types IS NULL "
    "AND mapping_rows IS NOT NULL AND mapping_rows::jsonb @> '[{\"source\": \"numero_facture\"}]'::jsonb",
    "UPDATE integrations SET doc_types = '[]'::json WHERE doc_types IS NULL",
    # Données sensibles : aucune autorisation pour les intégrations existantes (choix explicite de l'administrateur)
    "ALTER TABLE integrations ADD COLUMN IF NOT EXISTS sensitive_types JSON",
    "UPDATE integrations SET sensitive_types = '[]'::json WHERE sensitive_types IS NULL",
    "ALTER TABLE integration_deliveries ADD COLUMN IF NOT EXISTS resend BOOLEAN NOT NULL DEFAULT FALSE",
    "CREATE INDEX IF NOT EXISTS ix_integrations_template_id ON integrations (template_id)",
    # Anciens mappings {cible: source} repris en lignes (type déduit du champ source), sans rien effacer ;
    # aucune ligne n'est marquée obligatoire : rien ne change pour les envois existants
    """UPDATE integrations SET mapping_rows = (
        SELECT json_agg(json_build_object(
            'target', m.key, 'source', m.value, 'required', false, 'label', '',
            'type', CASE
                WHEN m.value IN ('montant_ht', 'tva', 'montant_ttc', 'montant', 'quantite', 'prix_unitaire',
                                 'solde_initial', 'solde_final', 'total_debits', 'total_credits') THEN 'nombre'
                WHEN m.value IN ('date_emission', 'date', 'echeance', 'date_debut', 'date_fin') THEN 'date'
                WHEN m.value = 'devise' THEN 'devise'
                ELSE 'texte' END) ORDER BY m.key)
        FROM json_each_text(integrations.mapping) AS m WHERE m.value IS NOT NULL AND m.value <> '')
    WHERE mapping IS NOT NULL AND mapping_rows IS NULL""",
]

# ─── Recherche plein texte ───
# Configuration « simple » (numéros et noms gardés tels quels, toutes langues) + unaccent si l'extension
# est disponible (« echeance » trouve « échéance »). La même expression sert aux index et aux requêtes
# (api/documents.py : SEARCH_CONFIG). Texte OCR tronqué : un tsvector est limité à 1 Mo.
SEARCH_CONFIG = "documind_search"
SEARCH_STATEMENTS = [
    "DROP INDEX IF EXISTS ix_extraction_fields_value_tsv",  # v1 : config 'simple' sans unaccent
    "ALTER TABLE documents DROP COLUMN IF EXISTS search_tsv",
    "ALTER TABLE documents ADD COLUMN IF NOT EXISTS search_vector tsvector GENERATED ALWAYS AS "
    f"(to_tsvector('{SEARCH_CONFIG}'::regconfig, coalesce(filename, '') || ' ' || "
    "left(coalesce(ocr_text, ''), 200000))) STORED",
    "CREATE INDEX IF NOT EXISTS ix_documents_search_vector ON documents USING GIN (search_vector)",
    "CREATE INDEX IF NOT EXISTS ix_extraction_fields_value_search ON extraction_fields "
    f"USING GIN (to_tsvector('{SEARCH_CONFIG}'::regconfig, coalesce(value, '')))",
]


def _search_config(conn) -> None:
    """Crée la configuration de recherche une fois ; sans droit sur l'extension, recherche sensible aux accents."""
    if conn.execute(text("SELECT 1 FROM pg_ts_config WHERE cfgname = :n"), {"n": SEARCH_CONFIG}).first():
        return
    try:
        with conn.begin_nested():
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        unaccent = True
    except Exception as exc:
        log.warning("Extension unaccent indisponible (%s) : recherche sensible aux accents", str(exc)[:120])
        unaccent = False
    conn.execute(text(f"CREATE TEXT SEARCH CONFIGURATION {SEARCH_CONFIG} (COPY = simple)"))
    if unaccent:
        conn.execute(
            text(
                f"ALTER TEXT SEARCH CONFIGURATION {SEARCH_CONFIG} "
                "ALTER MAPPING FOR hword, hword_part, word WITH unaccent, simple"
            )
        )


# Journal d'audit en ajout seul : toute modification ou suppression est refusée par la base
AUDIT_FUNCTION = """CREATE OR REPLACE FUNCTION documind_audit_immutable() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs est en ajout seul : modification et suppression interdites';
END;
$$ LANGUAGE plpgsql"""
AUDIT_TRIGGERS = {
    "trg_audit_immutable": "CREATE TRIGGER trg_audit_immutable BEFORE UPDATE OR DELETE ON audit_logs "
    "FOR EACH ROW EXECUTE PROCEDURE documind_audit_immutable()",
    "trg_audit_no_truncate": "CREATE TRIGGER trg_audit_no_truncate BEFORE TRUNCATE ON audit_logs "
    "FOR EACH STATEMENT EXECUTE PROCEDURE documind_audit_immutable()",
}


def run() -> None:
    params = {"slug": settings.DEFAULT_TENANT_SLUG, "name": DEFAULT_TENANT_NAME}
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(424243)"))
        for sql in STATEMENTS:
            stmt = text(sql)
            conn.execute(stmt, {k: v for k, v in params.items() if f":{k}" in sql})
        _search_config(conn)
        for sql in SEARCH_STATEMENTS:
            conn.execute(text(sql))

        # Entrées d'audit antérieures au multi-tenant : rattachement unique, trigger levé le temps de l'UPDATE
        orphans = conn.execute(text("SELECT count(*) FROM audit_logs WHERE tenant_id IS NULL")).scalar()
        if orphans:
            for name in AUDIT_TRIGGERS:
                conn.execute(text(f"DROP TRIGGER IF EXISTS {name} ON audit_logs"))
            conn.execute(
                text(f"UPDATE audit_logs SET tenant_id = {_DEFAULT} WHERE tenant_id IS NULL"),
                {"slug": settings.DEFAULT_TENANT_SLUG},
            )

        conn.execute(text(AUDIT_FUNCTION))
        existing = {
            r[0]
            for r in conn.execute(
                text("SELECT tgname FROM pg_trigger WHERE tgrelid = 'audit_logs'::regclass AND NOT tgisinternal")
            )
        }
        for name, sql in AUDIT_TRIGGERS.items():
            if name not in existing:
                conn.execute(text(sql))


# ─── Migrations réversibles ───
# Les tables récentes sont créées par create_all (models.py) puis complétées ci-dessus ; leur retour arrière est
# décrit ici et s'exécute à la demande :  python -m app.core.migrate rollback <nom>
# Un retour arrière supprime la structure ET son contenu : à réserver à l'annulation d'une version.
ROLLBACKS = {
    "suggestions_regles": [
        # Suggestions et origine des règles ; les règles elles-mêmes sont conservées
        "DROP TABLE IF EXISTS rule_suggestions",
        "ALTER TABLE business_rules DROP COLUMN IF EXISTS suggestion_id",
        "ALTER TABLE business_rules DROP COLUMN IF EXISTS origin",
    ],
    "notifications_centralisees": [
        # États et préférences propres aux utilisateurs ; les notifications elles-mêmes sont conservées
        "DROP TABLE IF EXISTS notification_states",
        "DROP TABLE IF EXISTS notification_preferences",
        "DROP INDEX IF EXISTS ux_notifications_dedup",
        "DROP INDEX IF EXISTS ix_notifications_category",
        *[
            f"ALTER TABLE notifications DROP COLUMN IF EXISTS {c}"
            for c in ("type", "category", "priority", "link", "dedup_key", "audience", "updated_at")
        ],
    ],
    "assistant_hybride": [
        # États d'indexation et repères de page : supprimés sans toucher aux documents ni aux fragments
        "DROP TABLE IF EXISTS document_index_states",
        "ALTER TABLE document_chunks DROP COLUMN IF EXISTS page",
        "ALTER TABLE document_chunks DROP COLUMN IF EXISTS start_offset",
        "ALTER TABLE documents DROP COLUMN IF EXISTS page_starts",
    ],
    "analyse_achats": [
        # Rapprochements manuels et suivi des anomalies d'achat (tables create_all) ; documents non touchés
        "DROP TABLE IF EXISTS purchase_links",
        "DROP TABLE IF EXISTS purchase_anomaly_states",
    ],
    "analyse_contrats": [
        # Résultats de l'Analyse des contrats (table créée par create_all) ; les documents ne sont pas touchés
        "DROP TABLE IF EXISTS contract_analyses",
    ],
    "finetune_exports": [
        # Historique des exports de fine-tuning ; les fichiers chiffrés éventuels restent à purger du stockage
        "DROP TABLE IF EXISTS finetune_exports",
    ],
}


def rollback(name: str) -> None:
    if name not in ROLLBACKS:
        raise SystemExit(f"Migration inconnue : {name} (disponibles : {', '.join(ROLLBACKS)})")
    with engine.begin() as conn:
        for sql in ROLLBACKS[name]:
            conn.execute(text(sql))
    log.warning("Migration « %s » annulée", name)


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 3 and sys.argv[1] == "rollback":
        rollback(sys.argv[2])
    else:
        raise SystemExit("Usage : python -m app.core.migrate rollback <nom>")
