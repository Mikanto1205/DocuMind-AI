import { useCallback, useEffect, useRef, useState } from "react";
import { api, errMsg } from "@/shared/api/client";

export function useFetch<T>(url: string | null, params?: Record<string, unknown>, shouldPoll?: (d: T) => boolean) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef(shouldPoll);
  pollRef.current = shouldPoll;
  const key = JSON.stringify(params ?? {});

  const load = useCallback(async () => {
    if (!url) {
      setLoading(false);
      return;
    }
    try {
      const r = await api.get<T>(url, { params });
      setData(r.data);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, key]);

  useEffect(() => {
    setLoading(true);
    load();
  }, [load]);

  useEffect(() => {
    if (!data || !pollRef.current || !pollRef.current(data)) return;
    const t = setTimeout(load, 3000);
    return () => clearTimeout(t);
  }, [data, load]);

  return { data, loading, error, reload: load };
}
