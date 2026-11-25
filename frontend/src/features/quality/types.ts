// Qualité & conformité : jeu de référence, évaluations, alias, modèles ERP, recherche vectorielle, audit Merkle.
import type { Uuid } from "@/shared/types";

export interface RefCase {
  id: Uuid;
  name: string;
  doc_type: string;
  doc_type_label: string | null;
  document_id: Uuid;
  /** Statut actuel du document source (valide | integre). */
  doc_status: string | null;
  fields: number;
  /** Vérité terrain : valeurs attendues par champ. */
  expected: Record<string, string>;
  validated_at: string | null;
  validated_by: string | null;
  created_at: string;
}

/** Statistiques du jeu, calculées par le serveur sur les cas réels du tenant. */
export interface RefStats {
  documents: number;
  fields: number;
  /** Champs de référence renseignés (non vides). */
  fields_filled: number;
  /** Champs attendus : champs des documents sources ∪ champs de référence. */
  fields_expected: number;
  /** fields_filled / fields_expected en % ; null si le jeu est vide. */
  coverage: number | null;
  last_update: string | null;
}

export interface RefOverview {
  cases: RefCase[];
  stats: RefStats;
}

export interface RefCandidate {
  id: Uuid;
  filename: string;
  doc_type: string;
  doc_type_label: string | null;
  status: string;
}

export interface Run {
  id: Uuid;
  mode: string;
  model: string | null;
  status: string;
  total: number;
  done: number;
  precision: number | null;
  classification_accuracy: number | null;
  baseline: boolean;
  verdict: string | null;
  summary: { delta?: number; regressions?: number; improvements?: number; baseline_id?: Uuid; errors?: number } | null;
  started_at: string;
  finished_at: string | null;
  error: string | null;
}

export interface RunDetail extends Run {
  mismatches: { case: string; doc_type: string; field: string; expected: string; got: string | null }[];
}

export type AliasStatus = "proposee" | "validee" | "refusee" | "desactivee";

/** Correspondance d'harmonisation : nom alternatif → champ standard. */
export interface AliasRule {
  id: Uuid;
  alias: string;
  canonical: string;
  status: AliasStatus;
  source: "manuel" | "suggestion";
  doc_type: string | null;
  confidence: number | null;
  occurrences: number;
  applies_to: string[];
  created_at: string | null;
  created_by: string | null;
  decided_at: string | null;
  decided_by: string | null;
  updated_at: string | null;
  note: string | null;
  /** Champs harmonisés par cette règle lors des traitements. */
  applied: number;
}

export interface AliasData {
  proposals: AliasRule[];
  rules: AliasRule[];
  refused: AliasRule[];
  categories: { label: string; fields: string[] }[];
  builtin: { count: number; applied: number; items: { alias: string; canonical: string }[] };
  counts: { proposals: number; validated: number; disabled: number; refused: number };
}

export interface AliasDetail extends AliasRule {
  documents: { id: Uuid; filename: string; doc_type: string; processed_at: string | null }[];
  raw_documents: number;
  samples: string[];
  history: { action: string; label: string; user: string; at: string; details: Record<string, unknown> }[];
}

/** Vérification du journal d'audit : numéros d'entrées et de scellés (données signées). */
export interface IntegrityReport {
  ok: boolean;
  entries: number;
  seals: number;
  unsealed: number;
  chain_breaks: number[];
  problems: string[];
  altered: { seal_id: number; after_entry_id: number; up_to_entry_id: number } | null;
  public_key: string;
  retired_keys?: string[];
  last_seal: { id: number; created_at: string; last_entry_id: number; entry_count: number; merkle_root: string } | null;
}

// ─── Validation avant adoption (GET /quality/evaluation, /quality/runs, /quality/runs/{id}) ───

export type RunMode = "heuristique" | "complet" | "apprentissage";

/** Évaluation telle que présentée par le serveur (libellés métier inclus). */
export interface EvalRun extends Run {
  mode_label: string;
  verdict_label: string | null;
  prompt_version: string | null;
  decision: "adoptee" | "refusee" | null;
  decision_note: string | null;
  decided_at: string | null;
  decided_by: string | null;
}

export interface ConfigView {
  provider: string;
  model: string | null;
  prompt_version: string | null;
  extraction_rules: string;
  run: EvalRun | null;
}

export interface ProductionView extends ConfigView {
  source: "adoptee" | "serveur";
  adopted_at: string | null;
  adopted_by: string | null;
  previous_model: string | null;
}

export interface FieldDiff {
  case: string;
  doc_type: string;
  field: string;
  expected: string;
  before: string | null;
  after: string | null;
}

export interface Comparison {
  status: "amelioration" | "stable" | "regression" | "insuffisant";
  message: string;
  common_fields: number;
  common_cases?: number;
  precision_before?: number | null;
  precision_after?: number | null;
  delta?: number;
  classification_before?: number | null;
  classification_after?: number | null;
  improved?: FieldDiff[];
  regressed?: FieldDiff[];
  improved_count?: number;
  regressed_count?: number;
  classification_changes?: { case: string; expected: string; before: string | null; after: string | null }[];
  failures?: { case: string; doc_type: string; error: string }[];
  by_field?: { field: string; total: number; before: number | null; after: number | null }[];
  by_type?: { doc_type: string; total: number; before: number | null; after: number | null }[];
  recommendations?: string[];
}

export interface EvaluationOverview {
  status: string;
  last_evaluation: string | null;
  stats: {
    reference_documents: number;
    precision: number | null;
    precision_delta: number | null;
    classification: number | null;
    classification_delta: number | null;
    latest_mode: string | null;
    regressions: number | null;
  };
  production: ProductionView;
  candidate: ConfigView | null;
  candidates: { id: Uuid; label: string; precision: number | null; decision: string | null }[];
  comparison: Comparison;
  can_adopt: boolean;
  adoption_blocker: string | null;
  running: EvalRun | null;
}

export interface EvalRunDetail extends EvalRun {
  cases: {
    name: string;
    doc_type: string;
    predicted_type: string | null;
    classification_ok: boolean;
    error: string | null;
    fields_ok: number;
    fields_total: number;
  }[];
  fields_ok: number;
  fields_total: number;
  mismatches: { case: string; doc_type: string; field: string; expected: string; got: string | null }[];
  reference: EvalRun | null;
  comparison: Comparison | null;
}

// ─── Tableau de bord d'intégrité (GET /integrity/overview, /seals, /seals/{id}, /events, /proof/{id}) ───

export interface SealInfo {
  id: number;
  created_at: string;
  last_entry_id: number;
  entry_count: number;
  merkle_root: string;
  prev_seal_hash: string;
  seal_hash: string;
  signature: string;
  public_key: string;
}

export interface KeyInfo {
  public_key: string;
  active: boolean;
  first_used: string | null;
  last_used: string | null;
  seals: number;
}

export interface IntegrityOverview {
  health: "sain" | "avertissement" | "erreur";
  checked_at: string;
  problems: string[];
  warnings: string[];
  altered: { seal_id: number; after_entry_id: number; up_to_entry_id: number } | null;
  chain: { valid: boolean; count: number; broken_at: number | null; reason: string | null };
  kpis: { entries: number; sealed: number; unsealed: number; seals: number };
  seal_interval_minutes: number;
  keys: { current: KeyInfo; rotated_at: string | null; retired: KeyInfo[]; unknown: KeyInfo[] };
  last_seal: SealInfo | null;
}

export interface SealRow extends SealInfo {
  status: "valide" | "invalide";
  reason: string | null;
  key_active: boolean;
  new_entries: number;
}

export interface SealDetail extends SealInfo {
  status: "valide" | "invalide";
  checks: { label: string; ok: boolean }[];
  previous_seal_id: number | null;
  tenant_entries_covered: number;
  tenant_new_entries: number;
  tenant_range: [number, number] | null;
}

export interface AuditEvent {
  id: number;
  ts: string;
  user: string;
  action: string;
  family: string;
  entity: string;
  entity_id: number | null;
  details: Record<string, unknown>;
  hash: string;
  prev_hash: string;
  sealed: boolean;
}

export interface Paged<T> {
  total: number;
  page: number;
  size: number;
  items: T[];
}

export interface InclusionProof {
  seal: SealInfo;
  entry: { id: number; action: string; entity: string; ts: string };
  leaf: string;
  index: number;
  path: { side: "left" | "right"; hash: string }[];
  verified: boolean;
  signature_valid: boolean;
}

// ─── Recherche vectorielle (GET /quality/vector, /providers, POST /test, /reindex, /sync, /clean, /search) ───

export type VectorState = "desactive" | "configuration" | "indexation" | "erreur" | "operationnel";

export interface VectorRun {
  id: number;
  kind: "indexation" | "synchronisation" | "nettoyage";
  model: string | null;
  status: "running" | "done" | "error";
  total: number;
  done: number;
  ok: number;
  failed: number;
  chunks: number;
  errors: { document: string | null; filename: string | null; error: string }[];
  started_at: string;
  finished_at: string | null;
}

export interface VectorStatus {
  state: VectorState;
  checked_at: string;
  enabled: boolean;
  config: {
    provider: string;
    provider_label: string;
    base_url: string;
    model: string;
    source: "organisation" | "serveur";
    local: boolean;
    dimension: number | null;
    has_api_key: boolean;
    last_test_at: string | null;
    last_test_ok: boolean | null;
    last_test_error: string | null;
  } | null;
  counts: {
    eligible: number;
    indexable: number;
    excluded: number;
    indexed: number;
    pending: number;
    outdated: number;
    failed: number;
    chunks: number;
    coverage: number | null;
  };
  by_type: { doc_type: string; eligible: number; indexed: number }[];
  last_indexed_at: string | null;
  last_sync_at: string | null;
  running: VectorRun | null;
  runs: VectorRun[];
  failed_documents: { document: string | null; filename: string | null; error: string }[];
  feedback: { pertinent: number; partiel: number; non: number };
}

export interface EmbedProvider {
  id: string;
  label: string;
  base_url: string;
  models: Record<string, number>;
  needs_key: boolean;
}

export interface VectorDoc {
  id: Uuid;
  filename: string;
  doc_type: string;
  doc_type_label: string | null;
  reason?: string;
}

export interface SyncReport {
  model: string | null;
  eligible: number;
  up_to_date: number;
  current: VectorDoc[];
  missing: VectorDoc[];
  outdated: VectorDoc[];
  excluded: VectorDoc[];
  orphans: { filename: string; status: string; chunks: number }[];
  other_models: { model: string; chunks: number; documents: number }[];
  legacy: number;
  checked_at: string;
}

export interface CleanPreview {
  orphans: SyncReport["orphans"];
  other_models: SyncReport["other_models"];
  legacy: number;
  total_rows: number;
}

export interface VectorHit {
  document: { id: Uuid; filename: string; doc_type: string; doc_type_label: string | null; status: string };
  chunk_index: number;
  kind: "fiche" | "passage";
  excerpt: string;
  score: number;
  above_threshold: boolean;
}

/* ───────── Export fine-tuning ───────── */
export type FtFormat = "chat" | "prompt_completion" | "extraction";
export type FtTarget = "openai" | "mistral" | "together" | "huggingface" | "groq" | "autre";
export type FtCompat = { level: "compatible" | "a_verifier" | "incompatible"; message: string };

export interface FtCriteria {
  date_from: string | null;
  date_to: string | null;
  doc_types: string[];
  human_only: boolean;
  corrected_only: boolean;
  exclude_invalid: boolean;
  anonymize: boolean;
  exclude_bank: boolean;
  format: FtFormat;
  target: FtTarget;
}

export interface FtOverview {
  state: "pret" | "vide" | "erreur";
  state_label: string;
  checked_at: string;
  updated_at: string | null;
  stats: { corrected_documents: number; human_corrections: number; conforming: number; exports: number };
  doc_types: { id: string; label: string | null; count: number }[];
  formats: { id: FtFormat; label: string; usage: "llm" | "extraction" }[];
  targets: { id: FtTarget; label: string }[];
  compatibility: Record<string, FtCompat>;
  defaults: FtCriteria;
  retention_days: number;
  ner_enabled: boolean;
}

export interface FtExample {
  document: { id: Uuid; filename: string; doc_type: string; doc_type_label: string | null };
  status: "conforme" | "non_conforme" | "doublon";
  included: boolean;
  issues: { code: string; message: string }[];
  warnings: string[];
  fields: { name: string; type: string; ai: string | null; human: string; corrected: boolean }[];
  masked: Record<string, number>;
  bank_removed: string[];
  validated_at: string | null;
  validated_by: string | null;
  corrections: number;
}

export interface FtPreview {
  selected: number;
  conforme: number;
  non_conforme: number;
  doublon: number;
  exportable: number;
  corrections: number;
  by_issue: Record<string, number>;
  issue_labels: Record<string, string>;
  compatibility: FtCompat;
  warnings: string[];
  items: FtExample[];
  page: number;
  size: number;
  total: number;
}

export interface FtExport {
  id: Uuid;
  created_at: string;
  created_by: string | null;
  criteria: FtCriteria;
  format: FtFormat;
  format_label: string;
  target: FtTarget;
  target_label: string;
  status: "termine" | "echec";
  selected: number;
  conforming: number;
  nonconforming_included: number;
  exported: number;
  excluded: Record<string, number>;
  filename: string | null;
  file_size: number | null;
  sha256: string | null;
  available: boolean;
  expires_at: string | null;
  downloads: number;
  error: string | null;
  manifest?: {
    line: number;
    document: Uuid;
    doc_type: string;
    status: string;
    validated_at: string | null;
    corrected_fields: string[];
  }[];
}
