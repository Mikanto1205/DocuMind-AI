/** Contrats de l'API /purchases. */

export type Level = "faible" | "modere" | "eleve";
export type AnomalyStatus = "nouvelle" | "a_examiner" | "en_cours" | "resolue" | "ignoree";

export interface DocRef {
  id: string;
  filename: string;
  kind: string;
}

export interface PurchaseAnomaly {
  key: string;
  type: string;
  type_label: string;
  level: Level;
  title: string;
  description: string;
  documents: DocRef[];
  values: { label: string; value: string }[];
  gap: string | null;
  supplier: string | null;
  detected_at: string | null;
  recommendation: string;
  status: AnomalyStatus;
  status_label: string;
  status_note: string | null;
  status_at: string | null;
}

export interface DocRow {
  id: string;
  filename: string;
  kind: string;
  kind_label: string;
  supplier: string | null;
  reference: string | null;
  date: string | null;
  amount: number | null;
  currency: string | null;
  status: string;
  anomalies: number;
  category: string;
  imported_at: string | null;
}

export interface SupplierRow {
  key: string;
  name: string;
  nif: string | null;
  orders: number;
  invoices: number;
  deliveries: number;
  total: number;
  currency: string | null;
  average: number | null;
  anomalies: number;
  documents: number;
  other_currencies: boolean;
}

export interface Overview {
  currency: string | null;
  kpis: { total: number | null; invoices: number; orders: number; suppliers: number; anomalies: number; high: number };
  monthly: { month: string; amount: number }[];
  categories: { label: string; amount: number; share: number }[];
  top_suppliers: SupplierRow[];
  recent_anomalies: PurchaseAnomaly[];
  reconciliation: { dossiers: number; conformes: number; ecarts: number; incomplets: number; rate: number | null };
  latest: DocRow[];
  notes: string[];
  own_hint: { name: string; issued: number; received: number }[];
}

export interface Spending {
  currency: string | null;
  monthly: { month: string; amount: number }[];
  categories: { label: string; amount: number; share: number }[];
  suppliers: { label: string; amount: number }[];
  comparison: {
    current: number;
    previous: number;
    change: number | null;
    previous_start: string;
    previous_end: string;
  } | null;
  prices: {
    article: string;
    points: {
      date: string | null;
      price: number;
      currency: string | null;
      supplier: string | null;
      document: string;
    }[];
  }[];
  filters: { suppliers: [string, string][]; categories: string[] };
  notes: string[];
}

export interface SupplierDetail {
  key: string;
  name: string | null;
  nif: string[];
  categories: string[];
  documents: DocRow[];
  monthly: { month: string; amount: number }[];
  currency: string | null;
  prices: {
    article: string;
    quantity: number | null;
    price: number;
    currency: string | null;
    date: string | null;
    document: string;
  }[];
  anomalies: PurchaseAnomaly[];
  notes: string[];
}

export interface DossierItem {
  ref: string | null;
  label: string;
  q_quote?: number;
  ordered?: number | null;
  q_delivered?: number;
  q_invoice?: number;
  q_credit?: number;
  p_quote?: number;
  p_order?: number;
  p_invoice?: number;
}

export interface Dossier {
  key: string;
  status: "conforme" | "ecart" | "incomplet";
  label: string;
  supplier: string | null;
  members: {
    id: string;
    kind: string;
    kind_label: string;
    filename: string;
    reference: string | null;
    amount: number | null;
    currency: string | null;
    date: string | null;
  }[];
  reasons: string[];
  missing: string[];
  items: DossierItem[];
  gaps: {
    type: string;
    level: Level;
    article: string;
    title: string;
    values: { label: string; value: string }[];
    gap: string;
  }[];
}

export interface Reconciliation {
  dossiers: Dossier[];
  suggestions: { a: string; b: string; a_label: string; b_label: string; supplier: string | null; reason: string }[];
}

export interface DocDetail extends DocRow {
  supplier_nif: string | null;
  client: string | null;
  refs: Record<string, string>;
  fields: { name: string; value: string }[];
  lines: {
    ref: string | null;
    description: string;
    quantity: number | null;
    unit_price: number | null;
    total: number | null;
    delivered: number | null;
  }[];
  ocr_excerpt: string;
  dossier: Dossier | null;
  /** Anomalies d'achat concernant ce document (le champ « anomalies » hérité en donne le nombre) */
  controls: PurchaseAnomaly[];
  system_anomalies: { kind: string; message: string; severity: string }[];
  history: { action: string; user: string | null; at: string | null }[];
}
