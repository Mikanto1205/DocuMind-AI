export type Priority = "info" | "faible" | "moyenne" | "elevee" | "critique";
export type NotifType = "alerte" | "evenement";
export type Category =
  "finance" | "documents" | "contrats" | "rh" | "achats" | "livraisons" | "qualite" | "integrations";
export type EventFamily = "enregistrement" | "modification" | "suppression" | "activation" | "import_export" | "echec";

export interface AppNotification {
  id: string;
  type: NotifType;
  category: Category | null;
  category_label: string | null;
  priority: Priority;
  title: string;
  message: string;
  link: string | null;
  read: boolean;
  archived: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface NotificationPage {
  items: AppNotification[];
  total: number;
  unread: number;
}

export interface NotificationPrefs {
  events: Record<EventFamily, boolean>;
  categories: Record<Category, boolean>;
  min_priority: Priority;
  toast_duration: 3 | 5 | 8;
  available_categories: { key: Category; label: string }[];
}
