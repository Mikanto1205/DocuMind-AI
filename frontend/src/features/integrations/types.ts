import type { Uuid } from "@/shared/types";

export type ErpId = "odoo" | "dolibarr" | "generique";
export type FieldType = "texte" | "nombre" | "date" | "devise" | "tiers";

/** Correspondance : champ de l'ERP ← champ DocuMind. */
export interface MappingRow {
  target: string;
  source: string | null;
  type: FieldType;
  required: boolean;
  label: string;
}

/** Champ que le connecteur sait écrire (Odoo, Dolibarr) ; schéma libre pour le JSON. */
export interface ErpField {
  target: string;
  type: FieldType;
  required: boolean;
  label: string;
}

export interface SourceField {
  name: string;
  standard: boolean;
  /** Occurrences dans les documents validés (0 : champ standard jamais encore extrait). */
  count: number;
}

export interface Connection {
  url: string | null;
  database: string | null;
  login: string | null;
  has_secret: boolean;
  source: "integration" | "serveur";
  missing: string[];
  last_test_at: string | null;
  last_test_ok: boolean | null;
  last_test_error: string | null;
}

export interface Integration {
  id: Uuid;
  name: string;
  kind: string;
  kind_label: string;
  erp: ErpId;
  enabled: boolean;
  auto_send: boolean;
  configured: boolean;
  /** Types de documents acceptés (choisis + type du modèle associé). */
  doc_types: string[];
  doc_types_own: string[];
  template_doc_type: string | null;
  /** Types sensibles autorisés explicitement ; types considérés comme sensibles. */
  sensitive_types: string[];
  sensitive_known: string[];
  template: { id: Uuid; name: string; version: number } | null;
  template_version: number | null;
  /** Le modèle a changé depuis sa dernière copie dans cette intégration. */
  outdated: boolean;
  mapping_count: number;
  mapping_updated_at: string | null;
  mapping_updated_by: string | null;
  url: string | null;
  mapping: Record<string, string> | null;
  connection: Connection | null;
}

export interface IntegrationMapping {
  integration: Integration;
  erp: ErpId;
  fields: ErpField[];
  rows: MappingRow[];
  errors: string[];
  warnings: string[];
  /** Modèle tel que copié dans l'intégration : référence des adaptations. */
  base_rows: MappingRow[] | null;
  /** Version actuelle du modèle. */
  template_rows: MappingRow[] | null;
  templates: { id: Uuid; name: string; version: number; doc_type: string; rows: MappingRow[] }[];
  sources: SourceField[];
  types: { id: FieldType; label: string }[];
}

export interface TransformPreview {
  erp: ErpId;
  mapped: boolean;
  values: Record<string, unknown>;
  errors: { target: string | null; source: string | null; message: string }[];
  missing: string[];
  ready: boolean;
  payload: Record<string, unknown> | null;
}

export interface ErpTemplate {
  id: Uuid;
  name: string;
  erp: ErpId;
  erp_label: string;
  object: string | null;
  doc_type: string;
  description: string | null;
  rows: MappingRow[];
  version: number;
  builtin: boolean;
  modified: boolean;
  created_at: string | null;
  updated_at: string | null;
  updated_by: string | null;
  errors: string[];
  warnings: string[];
  integrations: { id: Uuid; name: string; version: number | null }[];
}

export interface ErpTemplatesData {
  templates: ErpTemplate[];
  erps: { id: ErpId; label: string; object: string; fields: ErpField[] }[];
  types: { id: FieldType; label: string }[];
  doc_types: string[];
  sources: Record<string, SourceField[]>;
}

/** Cause d'un échec d'envoi, traduite par le backend (integrations/errors.py). */
export interface DeliveryError {
  code: string;
  statut: string;
  message: string;
}

/** Un envoi d'un document vers un système cible (réussi ou échoué, manuel ou automatique). */
export interface Delivery {
  id: Uuid;
  integration: { id: Uuid; name: string };
  document: { id: Uuid; filename: string; doc_type: string; doc_type_label: string | null; status: string };
  auto: boolean;
  ok: boolean;
  /** Renvoi volontaire d'un document déjà transmis, confirmé par l'utilisateur. */
  resend: boolean;
  erp_id: string | null;
  /** Explication compréhensible (échec seulement) */
  erreur: DeliveryError | null;
  /** Détail technique, sans secret : envoyé aux administrateurs seulement */
  error: string | null;
  user_name: string | null;
  created_at: string;
}

export interface DeliverySystem {
  id: Uuid;
  name: string;
  kind: string;
  total: number;
  errors: number;
  last_at: string | null;
}

export interface Deliveries {
  systems: DeliverySystem[];
  /** Page demandée (limit/offset) */
  items: Delivery[];
  /** Nombre d'envois correspondant aux filtres (toutes pages) */
  total: number;
  /** Compteurs Tous / Réussis / Échecs pour le système et la période choisis */
  counts: { all: number; ok: number; erreur: number };
}
