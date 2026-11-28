/** Contrats de l'API /finance (lecture seule). */

export type Verdict = "conforme" | "a_verifier" | "anomalie";
export type Category = "facture" | "avoir" | "paiement" | "depense" | "releve";
export type PeriodKey = "7" | "30" | "90" | "365" | "all" | "custom";

export interface FinanceRow {
  id: string;
  filename: string;
  doc_type: string;
  type_label: string;
  category: Category;
  direction: string | null;
  party: string | null;
  party_role: string;
  amount: number | null;
  amount_source: "champ" | "texte";
  party_source: "champ" | "nif";
  currency: string | null;
  date: string | null;
  date_source: "document" | "import";
  imported_at: string | null;
  status: string;
  verdict: Verdict;
  reasons: string[];
  anomalies: number;
  duplicate: boolean;
}

export interface CurrencyAmounts {
  currency: string;
  documents: number;
  facture: number;
  paiement: number;
  depense: number;
  avoir: number;
  counts: Record<"facture" | "paiement" | "depense" | "avoir", number>;
}

export interface EvolutionPoint {
  period: string;
  facture: number;
  paiement: number;
  depense: number;
  avoir: number;
}

export interface FinanceResults {
  period: { start: string | null; end: string | null };
  basis: "document" | "import";
  kpis: {
    analyzed: number;
    previous: number | null;
    conformes: number;
    a_verifier: number;
    anomalies: number;
    validated: number;
  };
  amounts: CurrencyAmounts[];
  by_type: { category: Category; label: string; count: number }[];
  evolution: {
    unit: "day" | "week" | "month";
    series: { currency: string; documents: number; points: EvolutionPoint[] }[];
  };
  anomaly_types: { key: string; label: string; count: number; documents: number }[];
  rows: FinanceRow[];
  truncated: boolean;
  notes: string[];
}

export interface FinanceCheck {
  label: string;
  result: "ok" | "echec" | "non_verifiable" | "en_attente";
  detail: string;
}

export interface FinanceDocument {
  financial: boolean;
  id: string;
  filename: string;
  doc_type: string;
  type_label: string;
  category: Category;
  direction: string | null;
  status: string;
  verdict: Verdict;
  reasons: string[];
  party: string | null;
  party_role: string;
  party_source: "champ" | "nif";
  amount_source: "champ" | "texte";
  amounts: { ht: number | null; tva: number | null; ttc: number | null; currency: string };
  date: string | null;
  date_source: "document" | "import";
  due: string | null;
  fields: { name: string; value: string }[];
  checks: FinanceCheck[];
  anomalies: {
    id: string;
    kind: string;
    family: string;
    severity: string;
    message: string;
    resolved: boolean;
    resolution_note: string | null;
    created_at: string | null;
  }[];
  history: { action: string; user: string | null; at: string | null; fields: string[] }[];
}

export interface ForecastFlow {
  kind: "encaissement" | "decaissement";
  nature: "confirme" | "estime";
  source: string;
  document: { id: string; filename: string; validated: boolean } | null;
  party: string | null;
  reference: string | null;
  amount: number;
  currency: string;
  date: string | null;
  due: string | null;
  late_days: number;
  basis?: string;
}

export interface ForecastPoint {
  start: string;
  end: string;
  inflow_confirmed: number;
  inflow_estimated: number;
  outflow_confirmed: number;
  outflow_estimated: number;
  net: number;
  cumulative: number;
  balance: number | null;
}

export interface Reliability {
  level: "insuffisante" | "faible" | "moyenne" | "elevee";
  label: string;
  months: number;
  variation?: number;
  explanation: string;
}

export interface ForecastCurrency {
  currency: string;
  treasury: number | null;
  balance_known: boolean;
  end_balance: number | null;
  kpis: {
    inflow_confirmed: number;
    inflow_estimated: number;
    outflow_confirmed: number;
    outflow_estimated: number;
    due_soon: { count: number; amount: number };
    receivables: { count: number; amount: number };
    undated_outflows: number;
  };
  timeline: ForecastPoint[];
  reliability: Reliability;
  reliability_inflows: Reliability | null;
}

export interface Forecast {
  today: string;
  horizon_months: 1 | 3 | 6 | 12;
  unit: "week" | "month";
  treasury: {
    amount: number;
    currency: string;
    date: string | null;
    document: { id: string; filename: string };
    validated: boolean;
    from_text: boolean;
  } | null;
  currencies: ForecastCurrency[];
  flows: ForecastFlow[];
  undated: ForecastFlow[];
  hypotheses: string[];
  notes: string[];
  insufficient: boolean;
}
