import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowLeftRight, CheckCircle2, ExternalLink, Info } from "lucide-react";
import { NumberedPager } from "@/shared/components/NumberedPager";
import type { HrAlert, HrComparison } from "@/features/hr/types";
import { humanMessage, LEVEL } from "@/features/hr/format";

const PAGE = 4;
const STATUS = {
  concorde: { label: "Concordant", tone: "bg-emerald-50 text-emerald-700", Icon: CheckCircle2 },
  explique: { label: "Écart expliqué", tone: "bg-blue-50 text-blue-700", Icon: Info },
  ecart: { label: "Écart à vérifier", tone: "bg-amber-50 text-amber-700", Icon: AlertTriangle },
};

/** Alertes RH hiérarchisées (élevé → faible) et analyse croisée des documents d'un même employé. */
export function HrAlerts({
  alerts,
  comparisons,
  search,
}: {
  alerts: HrAlert[];
  comparisons: HrComparison[];
  search: string;
}) {
  const s = search.trim().toLowerCase();
  const list = alerts.filter(
    (a) => !s || [a.title, a.explanation, a.employee, a.document.filename].some((x) => x?.toLowerCase().includes(s)),
  );
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [search, alerts]);
  const visible = list.slice((page - 1) * PAGE, page * PAGE);

  return (
    <div className="grid gap-4 xl:grid-cols-2 fit:contents">
      <section
        className="card flex min-w-0 flex-col p-4 fit:col-span-3 fit:min-h-0 card-scroll"
        aria-label="Alertes RH"
      >
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <AlertTriangle size={18} className="text-amber-600" aria-hidden />
          Alertes et recommandations ({list.length})
        </h3>
        {list.length === 0 ? (
          <p className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            Aucune alerte RH{s ? " pour cette recherche" : ""}.
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {visible.map((a, i) => (
              <li key={`${a.title}-${i}`} className="rounded-lg border border-slate-200 p-3 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium text-slate-900">{humanMessage(a.title)}</p>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${LEVEL[a.level].tone}`}
                  >
                    {LEVEL[a.level].label}
                  </span>
                </div>
                <p className="text-[11px] text-slate-500">
                  {a.source}
                  {a.employee ? ` · ${a.employee}` : ""}
                </p>
                <p className="mt-1 text-xs text-slate-700">{humanMessage(a.explanation)}</p>
                <p className="mt-1 text-xs text-blue-800">Que faire : {a.recommendation}</p>
                <Link
                  to={`/documents/${a.document.id}`}
                  className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                >
                  <ExternalLink size={12} aria-hidden />
                  {a.document.filename}
                </Link>
              </li>
            ))}
          </ul>
        )}
        {list.length > PAGE && (
          <div className="mt-auto pt-3">
            <NumberedPager
              page={page}
              pageSize={PAGE}
              total={list.length}
              onPage={setPage}
              noun="alertes"
              label="Pagination des alertes RH"
            />
          </div>
        )}
      </section>

      <section className="card min-w-0 p-4 fit:col-span-3 fit:min-h-0 card-scroll" aria-label="Analyse croisée">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <ArrowLeftRight size={18} className="text-blue-600" aria-hidden />
          Analyse croisée des documents
        </h3>
        <p className="text-xs text-slate-500">
          Une différence n'est pas une erreur par principe : DocuMind cherche d'abord ce qui l'explique (prorata,
          avenant…).
        </p>
        {comparisons.length === 0 ? (
          <p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-500">
            Aucun employé n'a encore plusieurs documents à rapprocher (contrat, bulletin, attestation…).
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {comparisons.map((c, i) => {
              const st = STATUS[c.status];
              return (
                <li key={`${c.kind}-${i}`} className="rounded-lg border border-slate-200 p-3 text-sm">
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-medium text-slate-900">{c.title}</p>
                    <span
                      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${st.tone}`}
                    >
                      <st.Icon size={12} aria-hidden />
                      {st.label}
                    </span>
                  </div>
                  {c.person && <p className="text-[11px] text-slate-500">{c.person}</p>}
                  <p className="mt-1 text-xs text-slate-700">{c.explanation}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Documents comparés : {c.documents.map((d) => d.label ?? d.filename).join(" ↔ ")}
                  </p>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
