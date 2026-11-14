import type { Uuid } from "@/shared/types";

export interface Integration {
  id: Uuid;
  name: string;
  kind: string;
  url: string | null;
  enabled: boolean;
  auto_send: boolean;
  mapping: Record<string, string> | null;
}

/** Cause d'un échec d'envoi, traduite par le backend (integrations/errors.py). */
export interface DeliveryError {
  code: string;
  statut: string;
  message: string;
}

/** Un envoi d'un document vers un système cible (réussi ou échoué, manuel ou automatique). */
export interface Delivery {
  id: Uuid;
  integration: { id: Uuid; name: string };
  document: { id: Uuid; filename: string; doc_type: string; doc_type_label: string | null; status: string };
  auto: boolean;
  ok: boolean;
  /** Explication compréhensible (échec seulement) */
  erreur: DeliveryError | null;
  /** Détail technique, sans secret : envoyé aux administrateurs seulement */
  error: string | null;
  user_name: string | null;
  created_at: string;
}

export interface DeliverySystem {
  id: Uuid;
  name: string;
  kind: string;
  total: number;
  errors: number;
  last_at: string | null;
}

export interface Deliveries {
  systems: DeliverySystem[];
  items: Delivery[];
}
