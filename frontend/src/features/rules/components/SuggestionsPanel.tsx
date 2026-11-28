import { useState } from "react";
import { FileText, Lightbulb, SearchCheck } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import type { RuleSuggestion, SuggestionStatus } from "@/features/rules/types";
import { fmtDateTime, SEVERITIES } from "@/features/rules/labels";
import { SuggestionDialog } from "@/features/rules/components/SuggestionDialog";

const FILTERS: [SuggestionStatus | "", string][] = [
  ["en_attente", "En attente"],
  ["acceptee", "Acceptées"],
  ["refusee", "Refusées"],
  ["", "Toutes"],
];
const STATUS_TONE: Record<SuggestionStatus, string> = {
  en_attente: "bg-amber-50 text-amber-800 ring-amber-200",
  acceptee: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  refusee: "bg-slate-100 text-slate-600 ring-slate-200",
};

/** Suggestions de règles issues de l'analyse automatique des documents : à examiner, jamais appliquées seules. */
export function SuggestionsPanel({
  canDecide,
  typeName,
  onChanged,
}: {
  canDecide: boolean;
  typeName: (t: string) => string;
  onChanged: () => void;
}) {
  const [status, setStatus] = useState<SuggestionStatus | "">("en_attente");
  const { data, loading, error, reload } = useFetch<RuleSuggestion[]>("/rules/suggestions", {
    status: status || undefined,
  });
  const [open, setOpen] = useState<RuleSuggestion | null>(null);

  return (
    <section className="card p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="flex items-center gap-2 font-semibold text-slate-900">
            <Lightbulb size={18} className="text-violet-600" aria-hidden />
            Suggestions de règles
          </h3>
          <p className="mt-0.5 max-w-3xl text-xs text-slate-500">
            Proposées par l'analyse automatique de chaque document traité (corrections humaines, champs habituels,
            formats récurrents, montants inhabituels). Elles ne s'appliquent qu'après la décision d'un administrateur.
          </p>
        </div>
        <div className="flex gap-1" role="group" aria-label="Statut des suggestions">
          {FILTERS.map(([k, label]) => (
            <button
              key={label}
              type="button"
              aria-pressed={status === k}
              onClick={() => setStatus(k)}
              className={`chip !py-1 text-xs ${status === k ? "chip-on" : ""}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
      {!data ? (
        loading && <div className="shimmer mt-3 h-32 rounded-xl" aria-busy="true" />
      ) : data.length === 0 ? (
        <p className="mt-3 flex flex-col items-center gap-2 rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
          <SearchCheck size={22} aria-hidden />
          {status === "en_attente"
            ? "Aucune suggestion en attente : l'analyse n'a relevé aucune amélioration utile pour l'instant."
            : "Aucune suggestion pour ce filtre."}
        </p>
      ) : (
        <ul className="mt-3 grid gap-3 lg:grid-cols-2">
          {data.map((s) => (
            <li key={s.id} className="flex flex-col rounded-xl border border-slate-200 p-3 hover:border-violet-200">
              <div className="flex items-start justify-between gap-2">
                <p className="font-medium text-slate-900">{s.name}</p>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${STATUS_TONE[s.status]}`}
                >
                  {s.status_label}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-500">
                {typeName(s.doc_type)} · {s.source_label} · {fmtDateTime(s.created_at)}
                {s.documents_count > 1 ? ` · ${s.documents_count} documents` : ""}
              </p>
              <p className="mt-1.5 line-clamp-2 text-sm text-slate-600">{s.reason}</p>
              <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-2">
                <span className="flex min-w-0 items-center gap-1 text-xs text-slate-500">
                  <FileText size={13} className="shrink-0" aria-hidden />
                  <span className="truncate">{s.document?.filename ?? "Document supprimé"}</span>
                  <span className={`ml-1 rounded-full px-1.5 text-[11px] ${SEVERITIES[s.severity].tone}`}>
                    {SEVERITIES[s.severity].label}
                  </span>
                </span>
                <button type="button" className="btn-secondary !px-3 !py-1 text-xs" onClick={() => setOpen(s)}>
                  {canDecide && s.status === "en_attente" ? "Examiner" : "Consulter"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {open && (
        <SuggestionDialog
          suggestion={open}
          canDecide={canDecide}
          typeName={typeName}
          onClose={() => setOpen(null)}
          onDecided={() => {
            setOpen(null);
            reload();
            onChanged();
          }}
        />
      )}
    </section>
  );
}
