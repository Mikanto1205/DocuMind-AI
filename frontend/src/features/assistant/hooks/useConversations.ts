import { useCallback, useEffect, useRef, useState } from "react";
import { api, errMsg } from "@/shared/api/client";
import type { ConversationPage, ConversationStatus, ConversationSummary } from "@/features/assistant/types";

export type PeriodFilter = "all" | "1" | "7" | "30" | "custom";

export interface ListFilters {
  status: ConversationStatus;
  search: string;
  period: PeriodFilter;
  start: string;
  end: string;
}

const PAGE_SIZE = 20;

/** Historique filtré, chargé page par page (« Charger plus ») ; repart de la page 1 à chaque changement de
 * filtre. `refresh` recharge les pages déjà affichées après une action (épingler, archiver…). */
export function useConversations(filters: ListFilters) {
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [counts, setCounts] = useState<ConversationPage["counts"] | null>(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const request = useRef(0);

  const params = useCallback(
    (p: number, size = PAGE_SIZE) => {
      const out: Record<string, string | number> = { status: filters.status, page: p, size };
      if (filters.search.trim()) out.search = filters.search.trim();
      if (filters.period === "custom") {
        if (filters.start) out.start_date = filters.start;
        if (filters.end) out.end_date = filters.end;
      } else if (filters.period !== "all") out.days = Number(filters.period);
      return out;
    },
    [filters],
  );

  const load = useCallback(
    async (p: number, replace: boolean, size = PAGE_SIZE) => {
      const id = ++request.current;
      setLoading(true);
      try {
        const r = await api.get<ConversationPage>("/assistant/conversations", { params: params(p, size) });
        if (id !== request.current) return; // réponse d'un ancien filtre
        setItems((cur) => (replace ? r.data.items : [...cur, ...r.data.items]));
        setTotal(r.data.total);
        setCounts(r.data.counts);
        setError(null);
      } catch (e) {
        if (id === request.current) setError(errMsg(e));
      } finally {
        if (id === request.current) setLoading(false);
      }
    },
    [params],
  );

  useEffect(() => {
    setPage(1);
    load(1, true);
  }, [load]);

  const more = () => {
    const next = page + 1;
    setPage(next);
    load(next, false);
  };

  // Recharge tout ce qui est affiché d'un coup (même nombre de lignes, plafonné par le serveur)
  const refresh = useCallback(() => load(1, true, Math.min(50, page * PAGE_SIZE)), [load, page]);

  return { items, total, counts, loading, error, hasMore: items.length < total, more, refresh };
}
