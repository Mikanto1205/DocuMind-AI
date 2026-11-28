/** Contrats de l'API /contracts. */

export type RiskLevel = "faible" | "modere" | "eleve";
export type CheckResult = "ok" | "echec" | "a_verifier" | "non_verifiable";

export interface Evidence {
  value: string | null;
  source: "champ" | "texte" | "absent";
  status: "trouve" | "a_verifier" | "non_detecte";
  excerpt: string | null;
  offset: number | null;
  page: number | null;
  confidence: number | null;
  note: string | null;
}

export interface Deadline {
  kind: string;
  label: string;
  date: string | null;
  days_left: number | null;
  status: "passee" | "proche" | "a_venir" | null;
  alert: boolean;
  computed: boolean;
  note: string | null;
  excerpt: string | null;
  page: number | null;
}

export interface ContractRow {
  id: string;
  filename: string;
  reference: string | null;
  kind: "principal" | "complementaire";
  category: string;
  category_label: string;
  type_label: string | null;
  complement: string | null;
  parties: string[];
  date: string | null;
  end_date: string | null;
  indefinite: boolean;
  risk_level: RiskLevel;
  risks: number;
  high_risks: number;
  lifecycle: "actif" | "a_venir" | "expire" | "inconnu";
  alerts: number;
  next_deadline: Deadline | null;
  status: "a_verifier" | "verifie";
  duplicate: boolean;
  children: number;
  parent: string | null;
  imported_at: string | null;
  doc_status: string;
}

export interface ContractOverview {
  kpis: { total: number; at_risk: number; high: number; deadlines: number; clear: number; to_review: number };
  by_category: { label: string; count: number }[];
  by_risk: { level: RiskLevel; label: string; count: number }[];
  evolution: { month: string; analysed: number; at_risk: number; deadlines: number }[];
  features: {
    identified: number;
    documents: number;
    clauses: number;
    risks: number;
    high_risks: number;
    alerts: number;
    compliance_checks: number;
    compliance_failures: number;
  };
  rows: ContractRow[];
  truncated: boolean;
  alert_days: number;
}

export interface Risk {
  code: string;
  level: RiskLevel;
  level_label: string;
  family: string;
  family_label: string;
  title: string;
  explanation: string;
  recommendation: string;
  excerpt: string | null;
  page: number | null;
}

export interface Clause {
  title: string;
  types: string[];
  labels: string[];
  excerpt: string;
  page: number | null;
}

export interface Identification {
  reference: Evidence;
  signature_date: Evidence;
  parties: { role: string; name: string; evidence: Evidence }[];
  subject: Evidence;
  amount: Evidence;
  amounts: { value: number; currency: string; main: boolean; evidence: Evidence }[];
  start_date: Evidence;
  end_date: Evidence;
  duration: Evidence;
  duration_months: number | null;
  indefinite: boolean;
  payment_terms: Evidence;
}

export interface ContractDetail {
  id: string;
  filename: string;
  doc_status: string;
  kind: "principal" | "complementaire";
  category: string;
  category_label: string;
  complement_label: string | null;
  classification: {
    label: string;
    confidence: number;
    reason: string;
    evidence: string | null;
    subtype: string | null;
  };
  identification: Identification;
  clauses: {
    clauses: Clause[];
    present: string[];
    mentioned: string[];
    obligations: { party: string; count: number; items: { text: string; page: number | null }[] }[];
  };
  clause_labels: Record<string, string>;
  risks: Risk[];
  risk_level: RiskLevel;
  deadlines: { items: Deadline[]; payments: Deadline[]; alerts: Deadline[]; auto_renewal: boolean; lifecycle: string };
  compliance: { label: string; result: CheckResult; detail: string }[];
  warnings: string[];
  ai: {
    used: boolean;
    reason: string | null;
    clauses?: { type: string; excerpt: string }[];
    risks?: (Risk & { source: string })[];
    rejected?: number;
  } | null;
  engine: string;
  status: "a_verifier" | "verifie";
  analyzed_at: string | null;
  automatic: boolean;
  reviewed_at: string | null;
  review_note: string | null;
  parent: { id: string; filename: string; source: string | null; reason: string | null } | null;
  children: { id: string; filename: string; label: string; source: string | null; reason: string | null }[];
  summary: string;
}
