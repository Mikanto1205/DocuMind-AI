import { useNavigate } from "react-router-dom";
import { api, errMsg } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";
import type { AppNotification } from "@/features/notifications/types";
import { notificationsChanged } from "@/features/notifications/store";

/** Actions communes à la cloche et à l'historique ; l'état est confirmé par le serveur avant tout affichage. */
export function useNotificationActions(reload: () => void, afterOpen?: () => void) {
  const nav = useNavigate();
  const toast = useToast();
  const call = async (url: string, done?: string) => {
    try {
      await api.post(url);
      reload();
      notificationsChanged();
      if (done) toast.success(done, { event: "modification" });
    } catch (e) {
      toast.error("Impossible de mettre à jour la notification.", { detail: errMsg(e) });
    }
  };
  return {
    open: async (n: AppNotification) => {
      if (!n.read) await call(`/notifications/${n.id}/read`);
      afterOpen?.();
      if (n.link) nav(n.link);
    },
    read: (n: AppNotification, read: boolean) => call(`/notifications/${n.id}/${read ? "read" : "unread"}`),
    archive: (n: AppNotification, archived: boolean) =>
      call(
        `/notifications/${n.id}/${archived ? "archive" : "unarchive"}`,
        archived ? "Notification archivée." : "Notification restaurée.",
      ),
    readAll: () => call("/notifications/read_all", "Toutes les notifications sont marquées comme lues."),
  };
}
