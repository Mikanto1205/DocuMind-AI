/** Contrat de l'API /hr/overview (lecture seule). */

export type Level = "faible" | "modere" | "eleve";
export type HrPeriod = "7" | "30" | "60" | "all" | "custom";

export interface HrDocRef {
  id: string;
  filename: string;
  label?: string;
}

export interface HrAlert {
  type: string;
  level: Level;
  title: string;
  explanation: string;
  recommendation: string;
  document: HrDocRef;
  employee: string | null;
  source: string;
}

export interface HrComparison {
  kind: string;
  title: string;
  person: string | null;
  status: "concorde" | "explique" | "ecart";
  level: Level | null;
  explanation: string;
  recommendation: string;
  documents: HrDocRef[];
}

export interface HrRow {
  id: string;
  name: string;
  filename: string;
  type: string;
  category: string;
  category_label: string;
  employee: string | null;
  date: string | null;
  verdict: "conforme" | "a_verifier" | "anomalie";
  level: Level | null;
  status: string;
  reasons: string[];
  restricted: boolean;
}

export interface Deadline {
  label: string;
  date: string | null;
  days_left: number | null;
  computed: boolean;
}

export interface HrOverview {
  can_see_people: boolean;
  kpis: {
    headcount: number | null;
    headcount_trend: number | null;
    active_contracts: number | null;
    expiring: number | null;
    anomalies: number;
    anomalies_detail: { controles: number; ecarts: number };
    /** amount null : total masqué (trop peu de bulletins pour un rôle sans accès individuel) */
    payroll: { amount: number | null; currency: string; slips: number; masked: boolean } | null;
    incomplete: number;
    documents: number;
  };
  charts: {
    departments: { label: string; count: number }[];
    departments_known: boolean;
    contract_types: { label: string; count: number }[];
    headcount: { month: string; count: number }[];
    payroll: { month: string; amount: number }[];
    payroll_currency: string | null;
    anomalies: { label: string; count: number }[];
    calendar: {
      label: string;
      date: string;
      days_left: number;
      employee: string | null;
      contract: string;
      id: string;
      computed: boolean;
    }[];
  };
  alerts: HrAlert[];
  comparisons: HrComparison[];
  pillars: {
    staff: {
      name: string;
      matricule: string | null;
      function: string | null;
      department: string | null;
      contract_type: string | null;
      entry: string | null;
      in_trial: boolean;
      documents: number;
    }[];
    candidates: number;
    contracts: {
      id: string;
      reference: string | null;
      type: string;
      employee: string | null;
      employer: string | null;
      start: string | null;
      end: string | null;
      indefinite: boolean;
      duration: string | null;
      trial_end: string | null;
      in_trial: boolean;
      lifecycle: string;
      risk_level: Level;
      essentials: { label: string; result: string; detail: string } | null;
      alerts: Deadline[];
      deadlines: Deadline[];
    }[];
    payslips: {
      id: string;
      filename: string;
      employee: string | null;
      period: string | null;
      currency: string | null;
      base: number | null;
      gross: number | null;
      net: number | null;
      deductions: number | null;
      bonuses: { label: string; amount: number }[];
      prorata_days: number | null;
    }[];
    attendance: HrRow[];
    training: HrRow[];
  };
  categories: { key: string; label: string; priority: boolean; count: number }[];
  rows: HrRow[];
  alert_days: number;
}
