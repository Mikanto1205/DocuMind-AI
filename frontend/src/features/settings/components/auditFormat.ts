import { ROLE_LABELS } from "@/shared/utils";
import type { AuditRow } from "@/features/settings/types";

export const RESULT_STYLES: Record<AuditRow["result"], string> = {
  reussie: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  echouee: "bg-red-50 text-red-800 ring-red-200",
  refusee: "bg-amber-50 text-amber-900 ring-amber-200",
};

/** Date et heure exactes (à la seconde), au format français. */
export const exactDate = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

export const roleLabel = (r: AuditRow["user"]) =>
  r.kind === "systeme" ? "Traitement automatique" : r.role ? (ROLE_LABELS[r.role] ?? r.role) : "—";
