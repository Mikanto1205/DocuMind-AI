import { useFetch } from "@/shared/hooks/useFetch";
import { TYPE_LABELS, typeLabel } from "@/shared/utils";

interface SeenType {
  type: string;
  label: string | null;
  count: number;
}

/** Types proposés dans les filtres et les règles : types connus + types reconnus par l'IA dans ce tenant. */
export function useDocTypes(): [string, string][] {
  const { data } = useFetch<SeenType[]>("/documents/types");
  const out = new Map(Object.entries(TYPE_LABELS).filter(([k]) => k !== "inconnu"));
  for (const t of data ?? []) if (!out.has(t.type) && t.type !== "inconnu") out.set(t.type, typeLabel(t.type, t.label));
  return [...out.entries()];
}
