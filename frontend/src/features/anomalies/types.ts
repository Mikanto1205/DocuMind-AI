import type { Uuid } from "@/shared/types";

export interface Anomaly {
  id: Uuid;
  document_id: Uuid;
  document_filename: string | null;
  kind: string;
  severity: string;
  message: string;
  related_document_id: Uuid | null;
  resolved: boolean;
  resolved_at: string | null;
  resolved_by_name: string | null;
  resolution_note: string | null;
  created_at: string;
}
