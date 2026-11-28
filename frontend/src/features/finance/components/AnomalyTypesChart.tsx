import { Link } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import type { FinanceResults } from "@/features/finance/types";

const COLORS: Record<string, string> = {
  doublon: "#7c3aed",
  calcul: "#dc2626",
  montant: "#ea580c",
  date: "#0891b2",
  manquant: "#f59e0b",
  fraude: "#be123c",
  rapprochement: "#2563eb",
  autre: "#64748b",
};

/** Types d'anomalies ouvertes sur les documents financiers de la période (classées d'après les contrôles réels). */
export function AnomalyTypesChart({ items }: { items: FinanceResults["anomaly_types"] }) {
  const max = Math.max(1, ...items.map((i) => i.count));
  return (
    <section className="card flex min-w-0 flex-col p-4 lg:col-span-2 xl:col-span-1 fit:min-h-0 card-scroll">
      <div className="flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <ShieldAlert size={18} className="text-blue-600" aria-hidden />
          Types d'anomalies détectées
        </h3>
        <Link to="/anomalies" className="text-xs font-medium text-blue-700 hover:underline">
          Voir les anomalies
        </Link>
      </div>
      {items.length === 0 ? (
        <p className="mt-6 text-sm text-slate-500">
          Aucune anomalie ouverte sur les documents financiers de la période.
        </p>
      ) : (
        <ul className="mt-3 space-y-2.5">
          {items.map((i) => (
            <li key={i.key} title={`${i.count} anomalie(s) sur ${i.documents} document(s)`}>
              <div className="flex items-baseline justify-between gap-2 text-sm">
                <span className="min-w-0 truncate text-slate-700">{i.label}</span>
                <span className="shrink-0 tabular-nums font-semibold text-slate-900">{i.count}</span>
              </div>
              <div className="mt-1 h-2 rounded-full bg-slate-100">
                <div
                  className="h-2 rounded-full"
                  style={{ width: `${(100 * i.count) / max}%`, background: COLORS[i.key] ?? "#64748b" }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
