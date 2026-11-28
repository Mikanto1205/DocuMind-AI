import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { Bell, BellOff, CheckCheck, History, Settings2 } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { Dialog } from "@/shared/components/Dialog";
import type { NotificationPage } from "@/features/notifications/types";
import { useUnread } from "@/features/notifications/store";
import { NotificationItem } from "@/features/notifications/components/NotificationItem";
import { NotificationCenter } from "@/features/notifications/components/NotificationCenter";
import { useNotificationActions } from "@/features/notifications/useNotificationActions";

const SETTINGS_ROLES = ["admin", "superviseur", "auditeur"];

/** Liste courte affichée sous la cloche (montée seulement à l'ouverture). */
function Panel({
  onClose,
  onHistory,
  style,
}: {
  onClose: () => void;
  onHistory: () => void;
  style: React.CSSProperties;
}) {
  const { user } = useAuth();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const { data, loading, reload } = useFetch<NotificationPage>("/notifications", {
    status: unreadOnly ? "unread" : "all",
    limit: 6,
  });
  const actions = useNotificationActions(reload, onClose);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.focus();
  }, []);

  return (
    <div
      ref={box}
      tabIndex={-1}
      role="dialog"
      aria-label="Notifications"
      style={style}
      className="fixed z-[90] flex max-h-[min(36rem,calc(100dvh-2rem))] w-[min(26rem,calc(100vw-1.5rem))] flex-col rounded-2xl border border-slate-200 bg-white text-slate-800 shadow-2xl outline-none animate-pop"
    >
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
        <div>
          <p className="font-semibold text-slate-900">Notifications</p>
          <p className="text-xs text-slate-500">
            {data ? `${data.unread} non lue${data.unread > 1 ? "s" : ""}` : "Chargement…"}
          </p>
        </div>
        {data && data.unread > 0 && (
          <button
            type="button"
            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
            onClick={actions.readAll}
          >
            <CheckCheck size={14} aria-hidden />
            Tout marquer comme lu
          </button>
        )}
      </div>
      <div className="flex gap-1 px-4 pt-2" role="group" aria-label="Afficher">
        {(
          [
            [false, "Toutes"],
            [true, "Non lues"],
          ] as const
        ).map(([v, label]) => (
          <button
            key={label}
            type="button"
            aria-pressed={unreadOnly === v}
            onClick={() => setUnreadOnly(v)}
            className={`chip !py-0.5 text-xs ${unreadOnly === v ? "chip-on" : ""}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-2">
        {!data ? (
          loading && <div className="shimmer m-2 h-24 rounded-xl" aria-busy="true" />
        ) : data.items.length === 0 ? (
          <p className="flex flex-col items-center gap-2 px-4 py-8 text-center text-sm text-slate-500">
            <BellOff size={22} aria-hidden />
            {unreadOnly ? "Aucune notification non lue." : "Aucune notification pour le moment."}
          </p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {data.items.map((n) => (
              <NotificationItem
                key={n.id}
                n={n}
                onOpen={actions.open}
                onRead={actions.read}
                onArchive={actions.archive}
              />
            ))}
          </ul>
        )}
      </div>
      <div className="flex items-center justify-between gap-2 border-t border-slate-100 px-4 py-2.5 text-sm">
        <button
          type="button"
          className="inline-flex items-center gap-1.5 font-medium text-blue-700 hover:underline"
          onClick={onHistory}
        >
          <History size={15} aria-hidden />
          Historique et archives
        </button>
        {user && SETTINGS_ROLES.includes(user.role) && (
          <Link
            to="/settings?tab=notifications"
            onClick={onClose}
            className="inline-flex items-center gap-1.5 text-slate-600 hover:text-slate-900"
          >
            <Settings2 size={15} aria-hidden />
            Préférences
          </Link>
        )}
      </div>
    </div>
  );
}

/** Cloche globale : badge des non lues, liste récente au clic, historique en fenêtre. */
export function NotificationBell({ tone = "dark" }: { tone?: "dark" | "light" }) {
  const unread = useUnread();
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState(false);
  const [style, setStyle] = useState<React.CSSProperties>({});
  const btn = useRef<HTMLButtonElement>(null);

  const place = useCallback(() => {
    const r = btn.current?.getBoundingClientRect();
    if (!r) return;
    const width = Math.min(416, window.innerWidth - 24);
    // À droite du bouton si la place le permet (barre latérale), sinon aligné sur le bord droit de l'écran
    const left = r.right + 8 + width <= window.innerWidth ? r.right + 8 : Math.max(12, r.right - width);
    const top = r.right + 8 + width <= window.innerWidth ? r.top : r.bottom + 8;
    setStyle({ left, top });
  }, []);
  useLayoutEffect(() => {
    if (open) place();
  }, [open, place]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        btn.current?.focus();
      }
    };
    const onDown = (e: MouseEvent) => {
      const t = e.target as HTMLElement;
      if (!t.closest('[aria-label="Notifications"]') && !btn.current?.contains(t)) setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("mousedown", onDown);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("resize", place);
    };
  }, [open, place]);

  const label = unread ? `Notifications : ${unread} non lue${unread > 1 ? "s" : ""}` : "Notifications";
  return (
    <>
      <button
        ref={btn}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={label}
        aria-expanded={open}
        aria-haspopup="dialog"
        title={label}
        className={`relative rounded-lg p-2 transition ${
          tone === "dark" ? "text-slate-300 hover:bg-white/10 hover:text-white" : "text-slate-600 hover:bg-slate-100"
        }`}
      >
        <Bell size={20} aria-hidden />
        {unread > 0 && (
          <span
            className="absolute -right-0.5 -top-0.5 min-w-[1.15rem] rounded-full bg-red-600 px-1 text-center text-[10px] font-bold leading-[1.15rem] text-white ring-2 ring-white"
            aria-hidden
          >
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open &&
        createPortal(
          <Panel
            style={style}
            onClose={() => setOpen(false)}
            onHistory={() => {
              setOpen(false);
              setHistory(true);
            }}
          />,
          document.body,
        )}
      {history && (
        <Dialog title="Historique des notifications" onClose={() => setHistory(false)} width="max-w-4xl">
          <NotificationCenter onNavigate={() => setHistory(false)} />
        </Dialog>
      )}
    </>
  );
}
