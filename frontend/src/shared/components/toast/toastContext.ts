import { createContext } from "react";

/** Confirmation immédiate d'une action (après la réponse réelle du serveur), commune à tous les modules. */
export type ToastKind = "success" | "error" | "warning" | "info";
/** Familles d'événements réglables dans Paramètres › Notifications d'événements et d'alertes. */
export type ToastEvent = "enregistrement" | "modification" | "suppression" | "activation" | "import_export" | "echec";
export interface ToastOptions {
  event?: ToastEvent;
  detail?: string;
}
export interface ToastPrefs {
  events: Partial<Record<ToastEvent, boolean>>;
  duration: number;
}
export interface ToastApi {
  success: (message: string, options?: ToastOptions) => void;
  error: (message: string, options?: ToastOptions) => void;
  warning: (message: string, options?: ToastOptions) => void;
  info: (message: string, options?: ToastOptions) => void;
  setPrefs: (prefs: ToastPrefs) => void;
}

export const ToastContext = createContext<ToastApi | null>(null);
