import { useEffect, useState } from "react";
import { BellOff, CheckCheck } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { Category, NotificationPage, NotifType, Priority } from "@/features/notifications/types";
import { CATEGORY, PRIORITIES, PRIORITY } from "@/features/notifications/format";
import { NotificationItem } from "@/features/notifications/components/NotificationItem";
import { useNotificationActions } from "@/features/notifications/useNotificationActions";

type Status = "unread" | "all" | "archived";
const STATUSES: [Status, string][] = [
  ["unread", "Non lues"],
  ["all", "Toutes"],
  ["archived", "Archivées"],
];

/** Historique des notifications : filtres (statut, catégorie, priorité, nature, période), pagination, actions. */
export function NotificationCenter({ onNavigate, pageSize = 6 }: { onNavigate?: () => void; pageSize?: number }) {
  const PAGE = pageSize;
  const [status, setStatus] = useState<Status>("all");
  const [category, setCategory] = useState<Category | "">("");
  const [priority, setPriority] = useState<Priority | "">("");
  const [type, setType] = useState<NotifType | "">("");
  const [days, setDays] = useState("");
  const [page, setPage] = useState(1);
  const filters = { status, category, priority, type, days };
  const { data, loading, error, reload } = useFetch<NotificationPage>("/notifications", {
    status,
    category: category || undefined,
    priority: priority || undefined,
    type: type || undefined,
    days: days || undefined,
    limit: PAGE,
    skip: (page - 1) * PAGE,
  });
  const actions = useNotificationActions(reload, onNavigate);
  // Filtre modifié : retour à la première page ; changement ailleurs (cloche) : nouvelle lecture
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => setPage(1), [JSON.stringify(filters)]);
  useEffect(() => {
    window.addEventListener("documind:notifications", reload);
    return () => window.removeEventListener("documind:notifications", reload);
  }, [reload]);
  const select = "input !w-auto !py-1.5 text-sm";

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex gap-1" role="group" aria-label="Statut">
          {STATUSES.map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={status === k}
              onClick={() => setStatus(k)}
              className={`chip !py-1 text-xs ${status === k ? "chip-on" : ""}`}
            >
              {label}
              {k === "unread" && data && data.unread > 0 ? ` (${data.unread})` : ""}
            </button>
          ))}
        </div>
        <select
          className={select}
          value={category}
          onChange={(e) => setCategory(e.target.value as Category | "")}
          aria-label="Catégorie"
        >
          <option value="">Toutes catégories</option>
          {(Object.keys(CATEGORY) as Category[]).map((c) => (
            <option key={c} value={c}>
              {CATEGORY[c].label}
            </option>
          ))}
        </select>
        <select
          className={select}
          value={priority}
          onChange={(e) => setPriority(e.target.value as Priority | "")}
          aria-label="Priorité"
        >
          <option value="">Toutes priorités</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {PRIORITY[p].label}
            </option>
          ))}
        </select>
        <select
          className={select}
          value={type}
          onChange={(e) => setType(e.target.value as NotifType | "")}
          aria-label="Nature"
        >
          <option value="">Alertes et événements</option>
          <option value="alerte">Alertes métier</option>
          <option value="evenement">Événements</option>
        </select>
        <select className={select} value={days} onChange={(e) => setDays(e.target.value)} aria-label="Période">
          <option value="">Toute la période</option>
          <option value="7">7 derniers jours</option>
          <option value="30">30 derniers jours</option>
          <option value="90">90 derniers jours</option>
        </select>
        {data && data.unread > 0 && status !== "archived" && (
          <button type="button" className="btn-secondary ml-auto !py-1.5 text-sm" onClick={actions.readAll}>
            <CheckCheck size={15} aria-hidden />
            Tout marquer comme lu
          </button>
        )}
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {!data ? (
        loading && <div className="shimmer mt-3 h-40 rounded-xl" aria-busy="true" />
      ) : data.items.length === 0 ? (
        <p className="mt-3 flex flex-col items-center gap-2 rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
          <BellOff size={22} aria-hidden />
          {status === "archived"
            ? "Aucune notification archivée."
            : status === "unread"
              ? "Aucune notification non lue."
              : "Aucune notification pour ces filtres."}
        </p>
      ) : (
        <ul className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-100" aria-busy={loading}>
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
      {data && data.total > PAGE && (
        <div className="mt-auto pt-3">
          <NumberedPager
            page={page}
            pageSize={PAGE}
            total={data.total}
            onPage={setPage}
            noun="notifications"
            label="Pagination des notifications"
          />
        </div>
      )}
    </div>
  );
}
