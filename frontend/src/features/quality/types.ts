// Qualité & conformité : jeu de référence, évaluations, alias, modèles ERP, recherche vectorielle, audit Merkle.
import type { Uuid } from "@/shared/types";

export interface RefCase {
  id: Uuid;
  name: string;
  doc_type: string;
  document_id: Uuid;
  fields: number;
  created_at: string;
}

export interface RefCandidate {
  id: Uuid;
  filename: string;
  doc_type: string;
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

export interface AliasSuggestion {
  alias: string;
  canonical: string;
  doc_type: string;
  count: number;
  score: number;
}

export interface AliasData {
  suggestions: AliasSuggestion[];
  builtin: number;
  canonical: string[];
  learned: { id: Uuid; alias: string; canonical: string }[];
}

export interface ErpTemplates {
  templates: { id: string; label: string; note: string; mapping: Record<string, string> }[];
  integrations: { id: Uuid; name: string; kind: string }[];
}

export interface VectorStatus {
  enabled: boolean;
  model: string;
  indexed: number;
  eligible: number;
  running: boolean;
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
