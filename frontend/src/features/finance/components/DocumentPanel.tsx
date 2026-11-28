import { useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, CircleDashed, Clock, ExternalLink, FileText, MousePointerClick, XCircle } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { EVENT_LABELS, fmtDate, humanize, KIND_LABELS, STATUS_LABELS } from "@/shared/utils";
import type { FinanceCheck, FinanceDocument } from "@/features/finance/types";
import { dateOnly, money } from "@/features/finance/format";
import { VerdictBadge } from "@/features/finance/components/FinanceTable";

type Section = "infos" | "controles" | "anomalies" | "historique";
const CHECK: Record<FinanceCheck["result"], { icon: typeof CheckCircle2; tone: string; label: string }> = {
  ok: { icon: CheckCircle2, tone: "text-emerald-600", label: "Réussi" },
  echec: { icon: XCircle, tone: "text-red-600", label: "Échec" },
  non_verifiable: { icon: CircleDashed, tone: "text-slate-400", label: "Non vérifiable" },
  en_attente: { icon: Clock, tone: "text-amber-600", label: "En attente" },
};

function Row({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="grid grid-cols-[8.5rem_1fr] gap-2 py-1 text-sm">
      <dt className="text-slate-500">{label}</dt>
      <dd className="min-w-0 break-words font-medium text-slate-800" dir="auto">
        {value || (
          <span
            className="font-normal text-slate-400"
            title="Information non extraite : à compléter dans la page Validation"
          >
            —
          </span>
        )}
      </dd>
    </div>
  );
}

/** Détail du document sélectionné : seules les informations réellement extraites sont affichées. */
export function DocumentPanel({ id }: { id: string | null }) {
  const [section, setSection] = useState<Section>("infos");
  const { data, loading, error } = useFetch<FinanceDocument>(id ? `/finance/documents/${id}` : null);

  if (!id)
    return (
      <aside className="card flex flex-col items-center justify-center gap-2 p-8 text-center text-sm text-slate-500 fit:min-h-0 card-scroll">
        <MousePointerClick size={28} className="text-slate-400" aria-hidden />
        Sélectionnez un document dans le tableau pour afficher ses informations, ses contrôles et ses anomalies.
      </aside>
    );
  if (error) return <aside className="card p-4 text-sm text-red-600">{error}</aside>;
  if (!data || (loading && data.id !== id))
    return <aside className="shimmer min-h-80 rounded-xl fit:min-h-0" aria-busy="true" />;

  const a = data.amounts;
  const open = data.anomalies.filter((x) => !x.resolved);
  const tabs: [Section, string][] = [
    ["infos", "Informations"],
    ["controles", "Contrôles"],
    ["anomalies", `Anomalies (${open.length})`],
    ["historique", "Historique"],
  ];
  return (
    <aside className="card min-w-0 p-4 fit:min-h-0 card-scroll" aria-label="Détail du document">
      <div className="flex items-start gap-3">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-red-50 text-red-600">
          <FileText size={20} aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-semibold text-slate-900" title={data.filename} dir="auto">
            {data.filename}
          </p>
          <p className="text-xs text-slate-500">
            {data.type_label} · {dateOnly(data.date)} · {STATUS_LABELS[data.status] ?? data.status}
          </p>
        </div>
        <VerdictBadge verdict={data.verdict} />
      </div>
      <Link
        to={`/documents/${data.id}`}
        className="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-blue-700 hover:underline"
      >
        <ExternalLink size={14} aria-hidden />
        Voir le document original
      </Link>

      <div className="mt-3 flex gap-1 border-b border-slate-200" role="tablist" aria-label="Détail du document">
        {tabs.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={section === k}
            className={`-mb-px border-b-2 px-2.5 py-2 text-xs font-semibold ${
              section === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
            onClick={() => setSection(k)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="mt-3" role="tabpanel">
        {section === "infos" && (
          <>
            <dl>
              <Row
                label={data.party_role}
                value={data.party && data.party_source === "nif" ? `${data.party} (retrouvé par son NIF)` : data.party}
              />
              {(data.category === "facture" || data.category === "avoir") && (
                <>
                  <Row label="Montant HT" value={a.ht !== null ? money(a.ht, a.currency) : null} />
                  <Row label="TVA" value={a.tva !== null ? money(a.tva, a.currency) : null} />
                </>
              )}
              <Row
                label={
                  data.category === "releve"
                    ? "Solde final"
                    : data.category === "facture" || data.category === "avoir"
                      ? "Montant TTC"
                      : "Montant"
                }
                value={
                  a.ttc !== null
                    ? `${money(a.ttc, a.currency)}${data.amount_source === "texte" ? " (lu dans le texte, à confirmer)" : ""}`
                    : null
                }
              />
              <Row
                label={data.date_source === "import" ? "Date d'import" : "Date du document"}
                value={dateOnly(data.date)}
              />
              {(data.category === "facture" || data.due) && (
                <Row label="Échéance" value={data.due ? dateOnly(data.due) : null} />
              )}
            </dl>
            {data.reasons.length > 0 && (
              <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                À examiner : {data.reasons.join(" · ")}
              </p>
            )}
            <details className="mt-3 text-sm">
              <summary className="cursor-pointer font-medium text-slate-700">
                Toutes les informations extraites ({data.fields.length})
              </summary>
              <dl className="mt-1 max-h-56 overflow-y-auto pr-1">
                {data.fields.map((f) => (
                  <Row key={f.name} label={humanize(f.name)} value={f.value} />
                ))}
              </dl>
            </details>
          </>
        )}

        {section === "controles" && (
          <ul className="space-y-2">
            {data.checks.map((c) => {
              const s = CHECK[c.result];
              return (
                <li key={c.label} className="flex gap-2 text-sm">
                  <s.icon size={17} className={`mt-0.5 shrink-0 ${s.tone}`} aria-label={s.label} />
                  <div>
                    <p className="font-medium text-slate-800">{c.label}</p>
                    <p className="text-xs text-slate-500">{c.detail}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        )}

        {section === "anomalies" &&
          (data.anomalies.length === 0 ? (
            <p className="flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
              <CheckCircle2 size={16} aria-hidden />
              Aucune anomalie détectée sur ce document.
            </p>
          ) : (
            <ul className="space-y-2">
              {data.anomalies.map((x) => (
                <li
                  key={x.id}
                  className={`rounded-lg border px-3 py-2 text-sm ${x.resolved ? "border-slate-200 bg-slate-50" : "border-red-100 bg-red-50/60"}`}
                >
                  <p className="flex flex-wrap items-center gap-x-2 font-medium text-slate-800">
                    {KIND_LABELS[x.kind] ?? x.kind}
                    <span className="text-xs font-normal text-slate-500">
                      {x.family} · gravité {x.severity}
                      {x.resolved && " · résolue"}
                    </span>
                  </p>
                  <p className="mt-0.5 text-xs text-slate-700">{x.message}</p>
                  {x.resolution_note && (
                    <p className="mt-0.5 text-xs text-slate-500">Résolution : {x.resolution_note}</p>
                  )}
                </li>
              ))}
            </ul>
          ))}

        {section === "historique" &&
          (data.history.length === 0 ? (
            <p className="text-sm text-slate-500">Aucun événement enregistré.</p>
          ) : (
            <ol className="space-y-2 border-l border-slate-200 pl-3">
              {data.history.map((e, i) => (
                <li key={`${e.at}-${i}`} className="text-sm">
                  <p className="font-medium text-slate-800">{EVENT_LABELS[e.action] ?? humanize(e.action)}</p>
                  <p className="text-xs text-slate-500">
                    {fmtDate(e.at)}
                    {e.user ? ` · ${e.user}` : " · automatique"}
                    {e.fields.length > 0 && ` · champs : ${e.fields.map(humanize).join(", ")}`}
                  </p>
                </li>
              ))}
            </ol>
          ))}
      </div>
    </aside>
  );
}
