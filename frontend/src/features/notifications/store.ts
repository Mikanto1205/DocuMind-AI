import { useEffect, useState } from "react";
import { api } from "@/shared/api/client";

/** Compteur de notifications non lues partagé (une seule interrogation du serveur pour toute l'application). */
let unread = 0;
const listeners = new Set<(n: number) => void>();
let timer: ReturnType<typeof setInterval> | null = null;
const POLL_MS = 60_000;

export function refreshUnread(): void {
  api
    .get<{ unread: number }>("/notifications/unread_count")
    .then((r) => {
      unread = r.data.unread;
      listeners.forEach((l) => l(unread));
    })
    .catch(() => {});
}

/** À appeler après une action qui change l'état (lu, archivé, préférences) : la cloche se met à jour. */
export function notificationsChanged(): void {
  refreshUnread();
  window.dispatchEvent(new Event("documind:notifications"));
}

export function useUnread(): number {
  const [n, setN] = useState(unread);
  useEffect(() => {
    listeners.add(setN);
    if (!timer) {
      refreshUnread();
      timer = setInterval(refreshUnread, POLL_MS);
    }
    return () => {
      listeners.delete(setN);
      if (!listeners.size && timer) {
        clearInterval(timer);
        timer = null;
      }
    };
  }, []);
  return n;
}
