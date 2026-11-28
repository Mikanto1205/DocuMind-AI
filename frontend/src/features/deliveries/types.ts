import type { Level } from "@/features/purchases/types";
import type { Dossier } from "@/features/purchases/types";

export type Flow = "toutes" | "entrantes" | "sortantes";
export type DeliveryPeriod = "1" | "7" | "30" | "90" | "all" | "custom";
export type DeliveryStatus = "livree" | "en_cours" | "partielle" | "en_retard" | "annulee";
export type Control = "conforme" | "a_verifier" | "ecart";

export interface DeliveryAnomaly {
  type: string;
  type_label: string;
  level: Level;
  reference: string;
  party: string | null;
  flow: "entrante" | "sortante";
  date: string | null;
  description: string;
  values: { label: string; value: string }[];
  documents: { id: string; filename: string; kind: string }[];
  gap?: string | null;
}

export interface DeliveryRow {
  id: string;
  filename: string;
  kind: string;
  kind_label: string;
  reference: string;
  flow: "entrante" | "sortante";
  party: string | null;
  carrier: string | null;
  planned: string | null;
  actual: string | null;
  document_date: string | null;
  shipped: string | null;
  remainder_due: string | null;
  status: DeliveryStatus;
  status_label: string;
  late_days: number | null;
  control: Control;
  order: string | null;
  lines: { ref: string | null; description: string; ordered: number | null; delivered: number | null }[];
  anomalies: DeliveryAnomaly[];
  doc_status: string;
  chain: { key: string; label: string; present: boolean }[];
}

export interface DeliveryOverview {
  kpis: {
    done: number;
    ongoing: number;
    late: number;
    anomalies: number;
    previous: {
      done: number;
      ongoing: number;
      late: number;
      total: number;
      anomalies: number;
      on_time_rate: number | null;
    } | null;
  };
  evolution: { unit: "day" | "week" | "month"; series: { period: string; entrantes: number; sortantes: number }[] };
  statuses: { key: DeliveryStatus; label: string; count: number }[];
  delays: {
    measured: number;
    lead_time: number | null;
    planned: number;
    on_time_rate: number | null;
    late: number;
    late_average: number | null;
    comparison: { reference: string; party: string | null; planned: string; actual: string; gap: number }[];
    remainders: { reference: string; party: string | null; due: string; late_days: number | null }[];
    ranking: { party: string; deliveries: number; on_time_rate: number }[];
  };
  anomalies: DeliveryAnomaly[];
  reconciliation: {
    deliveries: number;
    complete: number;
    types: {
      key: string;
      label: string;
      present: number;
      missing: number | null;
      in_use: boolean;
      cited_not_imported: number | null;
    }[];
    dossiers: number;
    conformes: number;
    ecarts: number;
    incomplets: number;
    items: Dossier[];
  };
  rows: DeliveryRow[];
  own_hint: { name: string; issued: number; received: number }[];
  notes: string[];
}
