import type { Anomaly } from "@/features/anomalies/types";
import type { Uuid } from "@/shared/types";

export interface Bbox {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface Field {
  id: Uuid;
  name: string;
  value: string | null;
  original_value: string | null;
  confidence: number;
  status: "ok" | "a_verifier" | "corrige";
  bbox: Bbox | null;
  /** Nom lu sur le document avant harmonisation (ex. « total_facture » pour montant_ttc). */
  source_name?: string | null;
}

export interface DocEvent {
  id: Uuid;
  action: string;
  details: Record<string, unknown>;
  user_name: string | null;
  created_at: string;
}

export interface DocComment {
  id: Uuid;
  kind: string;
  text: string;
  user_name: string | null;
  created_at: string;
}

export interface DocumentItem {
  id: Uuid;
  filename: string;
  mime_type: string;
  size_bytes: number;
  doc_type: string;
  doc_type_label?: string | null;
  status: string;
  stage: string | null;
  source: string;
  language: string | null;
  global_confidence: number | null;
  ocr_confidence: number | null;
  engine: string | null;
  processing_seconds: number | null;
  error_message: string | null;
  fraud_score: number;
  escalated: boolean;
  assigned_to: Uuid | null;
  assigned_to_name: string | null;
  uploaded_by_name: string | null;
  anomaly_count: number;
  created_at: string;
  validated_at: string | null;
}

export interface DocumentDetail extends DocumentItem {
  ocr_text: string | null;
  ocr_method: string | null;
  sha256: string;
  /** Données détaillées selon le type (CV : expériences, formations…) ; null si le type n'en a pas */
  structured: Record<string, unknown> | null;
  fields: Field[];
  anomalies: Anomaly[];
  events: DocEvent[];
  comments: DocComment[];
}

/** Document lié par le rapprochement (bon de commande, bon de livraison…). */
export interface LinkItem {
  id: Uuid;
  filename: string;
  doc_type: string;
  status: string;
  reference: string | null;
  montant_ttc: string | null;
}
