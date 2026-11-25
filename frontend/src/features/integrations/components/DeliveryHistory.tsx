import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { History } from "lucide-react";

import { TransmissionResult } from "@/features/integrations/components/TransmissionResult";
import type { Deliveries } from "@/features/integrations/types";
import { useFetch } from "@/shared/hooks/useFetch";
import { fmtDate, typeLabel } from "@/shared/utils";

const API_MAX = 1000; // borne de l'API /integrations/deliveries
const STATUSES: [string, string][] = [
  ["", "Tous"],
  ["ok", "Réussis"],
  ["erreur", "Échecs"],
];

/** Dossiers envoyés à chaque système cible : par système, réussis ou en échec, manuels ou automatiques. */
export function DeliveryHistory({ refreshKey }: { refreshKey: number }) {
  const [system, setSystem] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [days, setDays] = useState<number | null>(null);
  const { data, loading, error, reload } = useFetch<Deliveries>("/integrations/deliveries", {
    integration: system || undefined,
    status: status || undefined,
    days: days ?? undefined,
    limit: API_MAX,
  });

  useEffect(() => {
    if (refreshKey) reload();
  }, [refreshKey, reload]);
  const systems = data?.systems ?? [];
  const total = systems.reduce((n, s) => n + s.total, 0);
  const items = data?.items ?? [];
  const totalPages = Math.ceil(items.length / 10);
  const startIndex = (page - 1) * 10;
  const visible = items.slice(startIndex, startIndex + 10);
  return (
    <div className="card p-4">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        <History size={18} className="text-blue-600" />
        Historique des envois
      </h3>
      <p className="mt-1 text-xs text-slate-500">
        Chaque envoi vers un système cible, manuel ou automatique, réussi ou en échec.
      </p>

      <div className="mt-3 flex flex-wrap gap-2" role="tablist" aria-label="Système cible">
        <button
          role="tab"
          aria-selected={!system}
          className={`chip ${!system ? "chip-on" : ""}`}
          onClick={() => setSystem("")}
        >
          Tous les systèmes ({total})
        </button>
        {systems.map((s) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={system === s.id}
            className={`chip ${system === s.id ? "chip-on" : ""}`}
            onClick={() => setSystem(s.id)}
            title={s.last_at ? `Dernier envoi : ${fmtDate(s.last_at)}` : "Aucun envoi"}
          >
            {s.name} ({s.total}){s.errors > 0 && <span className="ml-1 text-red-600">· {s.errors} échec(s)</span>}
          </button>
        ))}
      </div>
      <div className="mt-2 flex gap-2" role="tablist" aria-label="Résultat">
        {STATUSES.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={status === k}
            className={`chip !py-1 text-xs ${status === k ? "chip-on" : ""}`}
            onClick={() => setStatus(k)}
          >
            {label}
          </button>
        ))}
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {loading && !data && <div className="shimmer mt-3 h-20 rounded-lg" />}
      {data && data.items.length === 0 && (
        <p className="mt-3 rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
          Aucun envoi pour ce filtre.
        </p>
      )}
      {data && data.items.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          {/* Largeurs fixes : un long message d'erreur ne doit pas déformer les autres colonnes */}
          <table className="w-full min-w-[800px] table-fixed text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th w-[18%]">Date</th>
                <th className="th w-[10%]">Système</th>
                <th className="th w-[32%]">Document</th>
                <th className="th w-[20%]">Mode</th>
                <th className="th w-[20%]">Résultat</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((d) => (
                <tr key={d.id}>
                  <td className="td whitespace-nowrap text-slate-500">{fmtDate(d.created_at)}</td>
                  <td className="td font-medium">{d.integration.name}</td>
                  <td className="td">
                    <Link
                      to={`/documents/${d.document.id}`}
                      className="block truncate text-blue-700 hover:underline"
                      dir="auto"
                      title={d.document.filename}
                    >
                      {d.document.filename}
                    </Link>
                    <span className="text-xs text-slate-400">
                      {typeLabel(d.document.doc_type, d.document.doc_type_label)}
                    </span>
                  </td>
                  <td className="td truncate text-xs text-slate-600">
                    {d.auto ? "Automatique" : `Manuel${d.user_name ? ` · ${d.user_name}` : ""}`}
                  </td>
                  <td className="td">
                    <TransmissionResult ok={d.ok} erreur={d.erreur} technical={d.error} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {/* --- PAGINATION EN BAS --- */}
      <div className="mt-4 flex flex-col sm:flex-row items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="text-sm text-slate-500">
          Affichage de <span className="font-semibold text-slate-900">{visible.length}</span> sur{" "}
          <span className="font-semibold text-slate-900">{items.length}</span> envois
        </div>

        <div className="flex items-center gap-2">
          {/* Menu Période rapide */}
          <select
            className="input w-auto py-1.5 text-sm"
            aria-label="Période des envois"
            value={days ?? ""}
            onChange={(e) => {
              setDays(e.target.value ? Number(e.target.value) : null);
              setPage(1);
            }}
          >
            <option value="">Toute la période</option>
            <option value="1">Aujourd'hui</option>
            <option value="7">7 derniers jours</option>
            <option value="30">30 derniers jours</option>
            <option value="90">90 derniers jours</option>
          </select>

          {/* Boutons de pagination */}
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Précédent
          </button>

          <span className="px-2 text-sm text-slate-600">
            Page {page} / {totalPages || 1}
          </span>

          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages || totalPages === 0}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Suivant
          </button>
        </div>
      </div>
    </div>
  );
}
