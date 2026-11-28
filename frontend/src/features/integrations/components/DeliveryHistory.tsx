import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { History } from "lucide-react";

import { TransmissionResult } from "@/features/integrations/components/TransmissionResult";
import type { Deliveries } from "@/features/integrations/types";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import { fmtDate, typeLabel } from "@/shared/utils";

const PAGE_SIZE = 4; // comme Documents, Validation, Exceptions et Anomalies
const STATUSES: [string, "all" | "ok" | "erreur", string][] = [
  ["", "all", "Tous"],
  ["ok", "ok", "Réussis"],
  ["erreur", "erreur", "Échecs"],
];

/** Dossiers envoyés à chaque système cible : par système, réussis ou en échec, manuels ou automatiques. */
export function DeliveryHistory({ refreshKey }: { refreshKey: number }) {
  const [system, setSystem] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [days, setDays] = useState<number | null>(null);
  // Pagination côté serveur : seules les 4 lignes de la page sont chargées, quel que soit le volume
  const { data, loading, error, reload } = useFetch<Deliveries>("/integrations/deliveries", {
    integration: system || undefined,
    status: status || undefined,
    days: days ?? undefined,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });

  useEffect(() => {
    if (refreshKey) reload();
  }, [refreshKey, reload]);
  // Nouveau filtre (système, résultat, période) : retour à la première page, dans le même rendu que le filtre
  // (une seule requête, pas d'ancienne page qui reviendrait après la bonne)
  const filterBy =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setPage(1);
    };
  const systems = data?.systems ?? [];
  const total = systems.reduce((n, s) => n + s.total, 0);
  const items = data?.items ?? [];
  const matching = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(matching / PAGE_SIZE));
  // Historique raccourci entre deux chargements : jamais une page vide au-delà de la dernière
  useEffect(() => {
    if (data) setPage((p) => Math.min(p, pages));
  }, [data, pages]);
  return (
    <div className="card p-4 lg:col-span-5 fit:col-span-5 fit:min-h-0 card-scroll">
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
          onClick={() => filterBy(setSystem)("")}
        >
          Tous les systèmes ({total})
        </button>
        {systems.map((s) => (
          <button
            key={s.id}
            role="tab"
            aria-selected={system === s.id}
            className={`chip ${system === s.id ? "chip-on" : ""}`}
            onClick={() => filterBy(setSystem)(s.id)}
            title={s.last_at ? `Dernier envoi : ${fmtDate(s.last_at)}` : "Aucun envoi"}
          >
            {s.name} ({s.total}){s.errors > 0 && <span className="ml-1 text-red-600">· {s.errors} échec(s)</span>}
          </button>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Résultat">
          {STATUSES.map(([k, countKey, label]) => (
            <button
              key={k}
              role="tab"
              aria-selected={status === k}
              className={`chip !py-1 text-xs ${status === k ? "chip-on" : ""}`}
              onClick={() => filterBy(setStatus)(k)}
            >
              {label}
              {data?.counts && ` (${data.counts[countKey]})`}
            </button>
          ))}
        </div>
        <select
          className="input ml-auto w-auto !py-1 text-sm"
          aria-label="Période des envois"
          value={days ?? ""}
          onChange={(e) => filterBy(setDays)(e.target.value ? Number(e.target.value) : null)}
        >
          <option value="">Toute la période</option>
          <option value="1">Aujourd'hui</option>
          <option value="7">7 derniers jours</option>
          <option value="30">30 derniers jours</option>
          <option value="90">90 derniers jours</option>
        </select>
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {loading && !data && <div className="shimmer mt-3 h-20 rounded-lg" />}
      {data && items.length === 0 && (
        <p className="mt-3 rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
          Aucun envoi pour ce filtre.
        </p>
      )}
      {data && items.length > 0 && (
        <div className="mt-3 overflow-x-auto">
          {/* Largeurs fixes : un long message d'erreur ne doit pas déformer les autres colonnes */}
          <table className="w-full min-w-[800px] table-fixed text-sm fit:min-w-0">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th w-[22%]">Date</th>
                <th className="th w-[13%]">Système</th>
                <th className="th w-[27%]">Document</th>
                <th className="th w-[16%]">Mode</th>
                <th className="th w-[22%]">Résultat</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((d) => (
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
                    {d.resend && <span className="block text-xs font-medium text-amber-700">Renvoi confirmé</span>}
                    {d.erp_id && <span className="block text-xs text-slate-500">N° ERP : {d.erp_id}</span>}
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
      {matching > 0 && (
        <div className="mt-3">
          <NumberedPager
            page={page}
            pageSize={PAGE_SIZE}
            total={matching}
            onPage={setPage}
            noun={matching > 1 ? "envois" : "envoi"}
            label="Pagination de l'historique des envois"
          />
        </div>
      )}
    </div>
  );
}
