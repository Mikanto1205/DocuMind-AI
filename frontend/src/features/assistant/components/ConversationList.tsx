import {
  Archive,
  ArchiveRestore,
  Copy,
  FileText,
  Loader2,
  MessageSquare,
  Pencil,
  Pin,
  PinOff,
  Search,
  Share2,
  Trash2,
} from "lucide-react";
import { ActionMenu } from "@/features/assistant/components/ActionMenu";
import type { ListFilters, PeriodFilter } from "@/features/assistant/hooks/useConversations";
import type { ConversationPage, ConversationStatus, ConversationSummary } from "@/features/assistant/types";
import { activityLabel, fullDate } from "@/features/assistant/utils";
import type { Uuid } from "@/shared/types";

const STATUSES: { key: ConversationStatus; label: string }[] = [
  { key: "toutes", label: "Toutes" },
  { key: "recentes", label: "Récentes" },
  { key: "epinglees", label: "Épinglées" },
  { key: "archivees", label: "Archivées" },
];

const PERIODS: { key: PeriodFilter; label: string }[] = [
  { key: "all", label: "Toutes les dates" },
  { key: "1", label: "Aujourd'hui" },
  { key: "7", label: "Les 7 derniers jours" },
  { key: "30", label: "Les 30 derniers jours" },
  { key: "custom", label: "Personnalisée" },
];

export interface ItemActions {
  pin: (c: ConversationSummary) => void;
  rename: (c: ConversationSummary) => void;
  archive: (c: ConversationSummary) => void;
  copy: (c: ConversationSummary) => void;
  remove: (c: ConversationSummary) => void;
}

/** Historique : recherche (titre et contenu), filtres d'état et de période, liste paginée progressivement. */
export function ConversationList({
  filters,
  onFilters,
  items,
  total,
  counts,
  loading,
  error,
  hasMore,
  onMore,
  current,
  onOpen,
  actions,
}: {
  filters: ListFilters;
  onFilters: (f: ListFilters) => void;
  items: ConversationSummary[];
  total: number;
  counts: ConversationPage["counts"] | null;
  loading: boolean;
  error: string | null;
  hasMore: boolean;
  onMore: () => void;
  current: Uuid | null;
  onOpen: (id: Uuid) => void;
  actions: ItemActions;
}) {
  const set = (patch: Partial<ListFilters>) => onFilters({ ...filters, ...patch });
  const filtered = !!filters.search.trim() || filters.period !== "all";

  return (
    <aside className="card flex h-full min-h-0 flex-col overflow-hidden" aria-label="Historique des conversations">
      <div className="space-y-2.5 border-b border-slate-100 p-3">
        <label className="relative block">
          <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={filters.search}
            onChange={(e) => set({ search: e.target.value })}
            placeholder="Rechercher par titre ou contenu…"
            aria-label="Rechercher une conversation"
            className="w-full rounded-lg border border-slate-200 py-1.5 pl-8 pr-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          />
        </label>

        <div className="flex flex-wrap gap-1" role="tablist" aria-label="Filtrer les conversations">
          {STATUSES.map((s) => (
            <button
              key={s.key}
              type="button"
              role="tab"
              aria-selected={filters.status === s.key}
              onClick={() => set({ status: s.key })}
              className={`chip !px-2.5 !py-1 ${filters.status === s.key ? "chip-on" : ""}`}
            >
              {s.label}
              {counts && (
                <span className={`tabular-nums ${filters.status === s.key ? "text-blue-100" : "text-slate-400"}`}>
                  {counts[s.key]}
                </span>
              )}
            </button>
          ))}
        </div>

        <select
          value={filters.period}
          onChange={(e) => set({ period: e.target.value as PeriodFilter })}
          aria-label="Période d'activité"
          className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-sm text-slate-700 outline-none focus:border-blue-500"
        >
          {PERIODS.map((p) => (
            <option key={p.key} value={p.key}>
              {p.label}
            </option>
          ))}
        </select>
        {filters.period === "custom" && (
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <input
              type="date"
              value={filters.start}
              max={filters.end || undefined}
              onChange={(e) => set({ start: e.target.value })}
              aria-label="Du"
              className="min-w-0 flex-1 rounded-md border border-slate-200 px-2 py-1 text-sm outline-none focus:border-blue-500"
            />
            au
            <input
              type="date"
              value={filters.end}
              min={filters.start || undefined}
              onChange={(e) => set({ end: e.target.value })}
              aria-label="Au"
              className="min-w-0 flex-1 rounded-md border border-slate-200 px-2 py-1 text-sm outline-none focus:border-blue-500"
            />
          </div>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {error && <p className="m-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        {loading && items.length === 0 && (
          <div className="space-y-2 p-1">
            {[0, 1, 2].map((k) => (
              <div key={k} className="shimmer h-16 rounded-lg" />
            ))}
          </div>
        )}
        {!loading && !error && items.length === 0 && (
          <div className="flex flex-col items-center px-4 py-10 text-center">
            <MessageSquare size={22} className="mb-2 text-slate-300" />
            <p className="text-sm font-medium text-slate-600">
              {filtered
                ? "Aucune conversation ne correspond"
                : filters.status === "archivees"
                  ? "Aucune conversation archivée"
                  : filters.status === "epinglees"
                    ? "Aucune conversation épinglée"
                    : "Aucune conversation pour l'instant"}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {filtered ? "Modifiez la recherche ou la période." : "Posez une question pour en démarrer une."}
            </p>
          </div>
        )}

        <ul className="space-y-1">
          {items.map((c) => {
            const active = current === c.id;
            return (
              <li key={c.id}>
                <div
                  className={`group relative rounded-lg border transition ${
                    active ? "border-blue-200 bg-blue-50/70" : "border-transparent hover:bg-slate-50"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => onOpen(c.id)}
                    aria-current={active ? "true" : undefined}
                    className="block w-full px-3 py-2.5 pr-9 text-left"
                  >
                    <span className="flex items-center gap-1.5">
                      {c.pinned && (
                        <Pin size={12} className="shrink-0 fill-blue-500 text-blue-500" aria-label="Épinglée" />
                      )}
                      {c.shared && <Share2 size={12} className="shrink-0 text-emerald-600" aria-label="Partagée" />}
                      <span className={`truncate text-sm font-medium ${active ? "text-blue-900" : "text-slate-800"}`}>
                        {c.title}
                      </span>
                    </span>
                    {c.preview && (
                      <span className="mt-0.5 line-clamp-2 text-xs text-slate-500">
                        {c.last_role === "user" ? "Vous : " : ""}
                        {c.preview}
                      </span>
                    )}
                    <span className="mt-1.5 flex items-center gap-3 text-[11px] text-slate-400">
                      <time dateTime={c.updated_at} title={fullDate(c.updated_at)}>
                        {activityLabel(c.updated_at)}
                      </time>
                      <span className="flex items-center gap-1" title="Messages">
                        <MessageSquare size={11} />
                        {c.messages}
                      </span>
                      <span className="flex items-center gap-1" title="Documents associés">
                        <FileText size={11} />
                        {c.documents}
                      </span>
                    </span>
                  </button>
                  <span
                    className={`absolute right-1.5 top-2 transition ${
                      active
                        ? "opacity-100"
                        : "opacity-100 lg:opacity-0 lg:group-focus-within:opacity-100 lg:group-hover:opacity-100"
                    }`}
                  >
                    <ActionMenu
                      label={`Actions sur « ${c.title} »`}
                      actions={[
                        {
                          label: c.pinned ? "Désépingler" : "Épingler",
                          icon: c.pinned ? PinOff : Pin,
                          onSelect: () => actions.pin(c),
                        },
                        { label: "Renommer", icon: Pencil, onSelect: () => actions.rename(c) },
                        {
                          label: c.archived ? "Désarchiver" : "Archiver",
                          icon: c.archived ? ArchiveRestore : Archive,
                          onSelect: () => actions.archive(c),
                        },
                        { label: "Copier le contenu", icon: Copy, onSelect: () => actions.copy(c) },
                        { label: "Supprimer", icon: Trash2, onSelect: () => actions.remove(c), danger: true },
                      ]}
                    />
                  </span>
                </div>
              </li>
            );
          })}
        </ul>

        {hasMore && (
          <button
            type="button"
            onClick={onMore}
            disabled={loading}
            className="mx-auto mt-2 flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-blue-600 hover:bg-blue-50 disabled:opacity-60"
          >
            {loading && <Loader2 size={13} className="animate-spin" />}
            Charger plus ({items.length} sur {total})
          </button>
        )}
      </div>
    </aside>
  );
}
