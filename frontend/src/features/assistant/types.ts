import type { Uuid } from "@/shared/types";

/** Source citée par l'assistant : `ref` est son rang dans la réponse ([#1], [#2]…). */
export interface ChatSource {
  id: Uuid;
  ref: number;
  filename: string;
  doc_type: string;
  status: string;
  doc_type_label?: string | null;
  /** Données validées par un humain (sinon extraites, non vérifiées). */
  validated?: boolean;
  /** Pages des passages utilisés (vide : page inconnue). */
  pages?: number[];
  excerpt?: string | null;
  methods?: string[];
}

export interface DocItem {
  id: Uuid;
  filename: string;
  doc_type: string;
  doc_type_label: string | null;
  status: string;
  validated: boolean;
  supplier?: string | null;
  reference?: string | null;
  date?: string | null;
  amount?: number | string | null;
  currency?: string | null;
  payment?: string | null;
  page?: number | null;
  excerpt?: string | null;
  matched?: { kind: string; value: string | number; field?: string | null; of?: number }[];
}

export type AnswerBlock =
  | {
      type: "stats";
      metric: "count" | "sum" | "avg" | "min" | "max";
      metric_label: string;
      field_label: string;
      doc_label: string;
      basis_label: string | null;
      period: string | null;
      supplier: string | null;
      payment: string | null;
      count: number;
      by_currency: { currency: string; count: number; sum: number; avg: number; min: number; max: number }[];
      validated: number;
      unvalidated: number;
    }
  | { type: "documents"; title: string; items: DocItem[]; truncated?: boolean }
  | {
      type: "values";
      items: {
        document: ChatSource;
        field: string;
        label: string;
        value: string | null;
        state: "valide" | "a_valider" | "absent";
        corrected?: boolean;
        excerpt?: string | null;
        page?: number | null;
      }[];
    }
  | { type: "table"; title: string; columns: string[]; rows: string[][]; validated?: boolean[] }
  | {
      type: "passages";
      items: { ref: number; document: ChatSource; page: number | null; excerpt: string; methods: string[] }[];
    };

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
  intent?: "calcul" | "recherche" | "extraction" | "comparaison" | "resume" | "information";
  method?: string;
  blocks?: AnswerBlock[];
  notices?: string[];
  /** Chemin suivi : type de question, filtres, méthode (« Comment j'ai trouvé »). */
  explain?: string[];
}

export interface AssistantCapabilities {
  lexical: boolean;
  vector: boolean;
  index: { en_attente: number; en_cours: number; indexe: number; echec: number; exclu: number } | null;
  generation: boolean;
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
