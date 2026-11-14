export interface Stats {
  total: number;
  processed: number;
  validated: number;
  pending: number;
  errors: number;
  open_anomalies: number;
  precision: number | null;
  automation_rate: number | null;
  avg_seconds: number | null;
  by_type: { type: string; count: number }[];
  timeline: { date: string; traites: number; en_attente: number }[];
}

export interface Savings {
  days: number;
  documents: number;
  corrected: number;
  manual_hours: number;
  review_hours: number;
  saved_hours: number;
  saved_percent: number | null;
  assumptions: { manual_minutes: number; review_seconds_clean: number; review_seconds_corrected: number };
}

export interface CashAlert {
  severity: string;
  message: string;
}

export interface Cashflow {
  enough_history: boolean;
  horizon_days: number;
  monthly_average: number;
  baseline: number;
  upcoming_total: number;
  ratio: number | null;
  threshold: number;
  history_count: number;
  weekly: { week_start: string; total: number }[];
  alerts: CashAlert[];
}
