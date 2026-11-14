import { CheckCircle2 } from "lucide-react";

import type { Anomaly } from "@/features/anomalies/types";
import { fmtDate } from "@/shared/utils";

/** « Résolue par X le … : motif » (page Anomalies et fiche du document). */
export function ResolutionNote({ anomaly }: { anomaly: Anomaly }) {
  return (
    <div className="mt-2 flex items-start gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
      <CheckCircle2 size={14} className="mt-0.5 shrink-0" />
      <p>
        Résolue
        {anomaly.resolved_by_name && (
          <>
            {" "}
            par <span className="font-medium">{anomaly.resolved_by_name}</span>
          </>
        )}
        {anomaly.resolved_at && <> le {fmtDate(anomaly.resolved_at)}</>}
        {anomaly.resolution_note ? (
          <>
            {" "}
            : <span dir="auto">{anomaly.resolution_note}</span>
          </>
        ) : (
          " (sans motif)"
        )}
      </p>
    </div>
  );
}
