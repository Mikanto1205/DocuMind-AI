import type { Uuid } from "@/shared/types";

export interface Rule {
  id: Uuid;
  name: string;
  doc_type: string;
  field: string;
  operator: string;
  value: string | null;
  severity: string;
  active: boolean;
}

/** Entrée du journal d'audit : numéros entiers conservés, ils font partie des données signées. */
export interface AuditEntry {
  id: number;
  user_id: number | null;
  action: string;
  entity: string;
  entity_id: number | null;
  details: Record<string, unknown>;
  ts: string;
  hash: string;
  prev_hash: string;
}
