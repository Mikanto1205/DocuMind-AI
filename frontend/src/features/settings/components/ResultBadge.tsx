import type { AuditRow } from "@/features/settings/types";
import { RESULT_STYLES } from "@/features/settings/components/auditFormat";

/** Résultat d'une opération : badge coloré et libellé (jamais la couleur seule). */
export function ResultBadge({ row }: { row: Pick<AuditRow, "result" | "result_label"> }) {
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${RESULT_STYLES[row.result]}`}
    >
      {row.result_label}
    </span>
  );
}
