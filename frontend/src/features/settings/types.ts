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

/** Ligne du tableau du journal d'audit (vue « tableau »). */
export interface AuditRow {
  id: number;
  ts: string;
  action: string;
  action_label: string;
  category: string;
  category_label: string;
  /** Opération expliquée : élément concerné et précisions sûres. */
  description: string;
  result: "reussie" | "echouee" | "refusee";
  result_label: string;
  /** Pseudonyme de l'adresse IP (HMAC) : l'adresse réelle n'est jamais enregistrée. */
  ip: string | null;
  /** Compte concerné par une action sur les utilisateurs. */
  target: string | null;
  user: {
    name: string;
    role: string | null;
    /** historique : rôle tracé à cette date ; actuel : jamais modifié ; actuel_non_trace : rôle de l'époque inconnu. */
    role_source: "historique" | "actuel" | "actuel_non_trace" | null;
    kind: "utilisateur" | "compte_vise" | "systeme";
  };
}

export interface AuditPage {
  total: number;
  items: AuditRow[];
}

export interface AuditEvent extends AuditRow {
  entity: { type: string; label: string; id: number | null; name: string | null };
  changes: { field: string; before: unknown; after: unknown }[];
  integrity: { hash: string; prev_hash: string };
}
