import type { Uuid } from "@/shared/types";

/** Source citée par l'assistant : `ref` est son rang dans la réponse ([#1], [#2]…). */
export interface ChatSource {
  id: Uuid;
  ref: number;
  filename: string;
  doc_type: string;
  status: string;
}

export interface ChatFacts {
  supplier: string | null;
  period: string | null;
  count: number;
  total_ttc: number;
}

/** Données d'une réponse (faits calculés, sources, origine), conservées avec le message. */
export interface ChatData {
  engine: string;
  sources: ChatSource[];
  facts: ChatFacts | null;
}

export interface ChatAnswer extends ChatData {
  answer: string;
  conversation: { id: Uuid; title: string };
}

export interface ChatMessage {
  role: "user" | "ai";
  text: string;
  data?: ChatData | null;
  created_at?: string;
  /** Message d'erreur local, jamais enregistré : la question peut être renvoyée. */
  failed?: boolean;
}

export type ConversationStatus = "toutes" | "recentes" | "epinglees" | "archivees" | "partagees";

export interface ConversationSummary {
  id: Uuid;
  title: string;
  created_at: string;
  updated_at: string;
  messages: number;
  documents: number;
  pinned: boolean;
  archived: boolean;
  shared: boolean;
  preview: string | null;
  last_role: "user" | "ai" | null;
}

export interface ConversationPage {
  total: number;
  page: number;
  size: number;
  items: ConversationSummary[];
  counts: Record<ConversationStatus, number>;
}

/** Document associé : joint par l'utilisateur, ou cité comme source par une réponse. */
export interface ConversationDocument {
  id: Uuid;
  filename: string;
  mime_type: string;
  size_bytes: number;
  doc_type: string;
  doc_type_label: string | null;
  status: string;
  created_at: string;
  origin: "joint" | "cite";
  added_at: string;
}

/** Détail : mêmes champs que la liste, mais `messages` et `documents` sont les listes complètes. */
export interface ConversationDetail extends Omit<ConversationSummary, "messages" | "documents"> {
  /** false : conversation partagée par un collègue, en lecture seule. */
  owner: boolean;
  messages: ChatMessage[];
  documents: ConversationDocument[];
}
