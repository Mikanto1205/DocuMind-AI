import type { Role, Uuid } from "@/shared/types";

export interface ExceptionItem {
  id: Uuid;
  filename: string;
  doc_type: string;
  status: string;
  global_confidence: number | null;
  fraud_score: number;
  escalated: boolean;
  assigned_to: Uuid | null;
  assigned_to_name: string | null;
  reasons: string[];
  priority: number;
  anomaly_count: number;
  error_message: string | null;
  comments_count: number;
  created_at: string;
  last_comment: { text: string; user: string | null; kind: string; at: string } | null;
}

export interface Assignee {
  id: Uuid;
  full_name: string;
  role: Role;
}
