import { useEffect, useMemo, useState } from "react";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import type { PurchaseAnomaly } from "@/features/purchases/types";
import { day, STATUS } from "@/features/purchases/format";
import { AnomalyDialog, Empty, LevelBadge, Loading, StatusBadge } from "@/features/purchases/components/shared";

const PAGE = 4;

/** Contrôle des achats : toutes les anomalies détectées, filtres, statut de traitement. */
export function ControlsView({
  refresh,
  canWrite,
  className = "",
}: {
  refresh: number;
  canWrite: boolean;
  className?: string;
}) {
  const { data, loading, error, reload } = useFetch<PurchaseAnomaly[]>("/purchases/anomalies", {
    r: refresh || undefined,
  });
  const [type, setType] = useState("");
  const [status, setStatus] = useState("ouvertes");
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<PurchaseAnomaly | null>(null);
  const types = useMemo(() => [...new Map((data ?? []).map((a) => [a.type, a.type_label])).entries()], [data]);
  const rows = (data ?? []).filter(
    (a) =>
      (!type || a.type === type) &&
      (status === "toutes" ||
        (status === "ouvertes" ? ["nouvelle", "a_examiner", "en_cours"].includes(a.status) : a.status === status)),
  );
  useEffect(() => setPage(1), [type, status]);
  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        {error}
      </p>
    );
  if (!data) return loading ? <Loading /> : null;
  const visible = rows.slice((page - 1) * PAGE, page * PAGE);

  return (
    <section
      className={`card flex min-w-0 flex-col p-4 fit:min-h-0 fit:p-3.5 ${className}`}
      aria-label="Alertes et anomalies"
    >
      <div className="flex shrink-0 flex-wrap items-center gap-2">
        <h3 className="mr-auto font-semibold text-slate-900">Alertes et anomalies ({rows.length})</h3>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={type}
          onChange={(e) => setType(e.target.value)}
          aria-label="Type d'anomalie"
        >
          <option value="">Tous les types</option>
          {types.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
        <select
          className="input !w-auto !py-1.5 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Statut"
        >
          <option value="ouvertes">À traiter</option>
          <option value="toutes">Toutes</option>
          {Object.entries(STATUS).map(([k, v]) => (
            <option key={k} value={k}>
              {v.label}
            </option>
          ))}
        </select>
      </div>
      <div
        className="fit-fill card-scroll flex flex-col fit:-mr-2 fit:pr-2"
        tabIndex={0}
        aria-label="Liste des anomalies"
      >
        {rows.length === 0 ? (
          <Empty>Aucune anomalie pour ces filtres.</Empty>
        ) : (
          <table className="mt-3 w-full table-fixed text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th !px-2 w-[34%]">Anomalie</th>
                <th className="th !px-2 w-[20%]">Fournisseur</th>
                <th className="th !px-2 w-[16%]">Écart</th>
                <th className="th !px-2 w-[10%]">Gravité</th>
                <th className="th !px-2 w-[11%]">Statut</th>
                <th className="th !px-2 w-[9%]">
                  <span className="sr-only">Action</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((a) => (
                <tr key={a.key} className="hover:bg-slate-50">
                  <td className="td !px-2 !py-2.5">
                    <span className="block truncate font-medium" title={a.title}>
                      {a.title}
                    </span>
                    <span className="text-xs text-slate-500">
                      {a.type_label} · {day(a.detected_at)}
                    </span>
                  </td>
                  <td className="td !px-2 !py-2.5">
                    <span className="block truncate">{a.supplier ?? "Non identifié"}</span>
                  </td>
                  <td className="td !px-2 !py-2.5">
                    <span className="block truncate text-xs" title={a.gap ?? ""}>
                      {a.gap ?? "Aucun"}
                    </span>
                  </td>
                  <td className="td !px-2 !py-2.5">
                    <LevelBadge level={a.level} />
                  </td>
                  <td className="td !px-2 !py-2.5">
                    <StatusBadge status={a.status} />
                  </td>
                  <td className="td !px-2 !py-2.5 text-right">
                    <button
                      type="button"
                      className="text-xs font-medium text-blue-700 hover:underline"
                      onClick={() => setOpen(a)}
                    >
                      Détail
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {rows.length > PAGE && (
          <div className="mt-3">
            <NumberedPager
              page={page}
              pageSize={PAGE}
              total={rows.length}
              onPage={setPage}
              noun="anomalies"
              label="Pagination des anomalies d'achat"
            />
          </div>
        )}
        <p className="mt-2 text-xs text-slate-500">
          Contrôles par règles fixes (aucun calcul confié à l'IA). Dépassement budgétaire : non contrôlé, aucun budget
          enregistré.
        </p>
      </div>
      {open && (
        <AnomalyDialog anomaly={open} canWrite={canWrite} onClose={() => setOpen(null)} onChanged={() => reload()} />
      )}
    </section>
  );
}
