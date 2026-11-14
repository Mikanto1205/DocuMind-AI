import type { Uuid } from "@/shared/types";

export type Operator = "gt" | "gte" | "lt" | "lte" | "eq" | "neq" | "contains" | "regex" | "required" | "empty";
/** Gravités du moteur d'anomalies ; « haute » bloque la validation du document. */
export type Severity = "info" | "moyenne" | "haute";
export type Category = "validation" | "finance" | "dates" | "format" | "conformite";
export type FieldKind = "number" | "date" | "text";
export type RuleStatus = "active" | "desactivee" | "erreur";

export interface RuleProblem {
  niveau: "erreur" | "avertissement";
  message: string;
}

export interface Rule {
  id: Uuid;
  name: string;
  description: string | null;
  category: Category | null;
  doc_type: string;
  field: string;
  field_kind: FieldKind;
  operator: Operator;
  value: string | null;
  severity: Severity;
  active: boolean;
  status: RuleStatus;
  /** Condition lisible, formulée par le serveur. */
  condition: string;
  problems: RuleProblem[];
  created_at: string | null;
  updated_at: string | null;
  updated_by: string | null;
}

export interface RuleInput {
  name: string;
  description: string | null;
  category: Category;
  doc_type: string;
  field: string;
  operator: Operator;
  value: string | null;
  severity: Severity;
  active: boolean;
}

export interface HistoryEvent {
  action: string;
  label: string;
  rule: string;
  changes: string[] | null;
  user: string | null;
  at: string;
}

export interface RuleDetail extends Rule {
  applications: { anomalies: number; ouvertes: number; documents: number; derniere: string | null };
  history: HistoryEvent[];
}

export interface FieldCatalog {
  fields: { name: string; kind: FieldKind; doc_types: string[] }[];
  operators: Record<FieldKind, Operator[]>;
}

export type TestOutcome =
  "respectee" | "non_respectee" | "champ_absent" | "donnees_insuffisantes" | "non_applicable" | "erreur_config";

export interface TestResult {
  outcome: TestOutcome;
  explanation: string;
  rule: string;
  field: string;
  found: string | null;
  expected: string;
  document: { id: Uuid; filename: string; doc_type: string; status: string };
  anomaly: { kind: string; severity: Severity; message: string } | null;
}
