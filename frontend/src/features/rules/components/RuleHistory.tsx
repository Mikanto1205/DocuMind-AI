import { useEffect, useState } from "react";
import { ArrowRight, History } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import { humanize } from "@/shared/utils";
import { fmtDateTime } from "@/features/rules/labels";
import type { HistoryEvent } from "@/features/rules/types";

const DOT: Record<string, string> = {
  "rule.create": "bg-violet-500",
  "rule.update": "bg-blue-500",
  "rule.toggle": "bg-emerald-500",
  "rule.duplicate": "bg-sky-500",
  "rule.delete": "bg-red-500",
  "rule_suggestion.accept": "bg-violet-500",
  "rule_suggestion.refuse": "bg-slate-400",
};

function Timeline({ events }: { events: HistoryEvent[] }) {
  return (
    <ol className="relative space-y-3 border-l border-slate-200 pl-4">
      {events.map((e, i) => (
        <li key={i} className="relative">
          <span
            className={`absolute -left-[1.3rem] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-white ${DOT[e.action] ?? "bg-slate-400"}`}
          />
          <p className="text-sm text-slate-800">
            <b className="font-semibold">{e.label}</b> — {e.rule}
            {e.changes?.length ? (
              <span className="text-xs text-slate-400"> ({e.changes.map(humanize).join(", ")})</span>
            ) : null}
          </p>
          <p className="text-xs text-slate-500">
            par {e.user ?? "inconnu"} · {fmtDateTime(e.at)}
          </p>
        </li>
      ))}
    </ol>
  );
}

/** Historique réel des règles, lu dans le journal d'audit (création, modification, activation, suppression). */
export function RuleHistory({ version, limit = 4 }: { version: number; limit?: number }) {
  const recent = useFetch<HistoryEvent[]>("/rules/history", { limit, v: version });
  // Partie « Historique » de la page : liste complète, filtrable entre décisions sur suggestions et règles
  const [kind, setKind] = useState<"" | "suggestions" | "regles">("");
  const events = (recent.data ?? []).filter(
    (e) => !kind || (kind === "suggestions") === e.action.startsWith("rule_suggestion."),
  );
  // Partie « Historique » : 4 événements par page, les suivants avec Précédent / Suivant
  const PAGE = 4;
  const paged = limit > 4;
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [kind, version]);
  const shown = paged ? events.slice((page - 1) * PAGE, page * PAGE) : events;
  const [all, setAll] = useState(false);
  const full = useFetch<HistoryEvent[]>(all ? "/rules/history" : null, { limit: 300, v: version });

  return (
    <section className="card flex h-full flex-col p-5">
      <div className="flex items-start justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900">
          <span className="rounded-lg bg-violet-50 p-1.5 text-violet-600">
            <History size={16} />
          </span>
          Historique des modifications
        </h3>
        {limit > 4 ? (
          <div className="flex gap-1" role="group" aria-label="Filtrer l'historique">
            {(
              [
                ["", "Tout"],
                ["suggestions", "Décisions sur les suggestions"],
                ["regles", "Règles créées ou modifiées"],
              ] as const
            ).map(([k, label]) => (
              <button
                key={label}
                type="button"
                aria-pressed={kind === k}
                onClick={() => setKind(k)}
                className={`chip !py-0.5 text-xs ${kind === k ? "chip-on" : ""}`}
              >
                {label}
              </button>
            ))}
          </div>
        ) : (
          !!recent.data?.length && (
            <button
              type="button"
              onClick={() => setAll(true)}
              className="inline-flex items-center gap-1 text-xs font-medium text-violet-700 hover:underline"
            >
              Voir tout
              <ArrowRight size={13} />
            </button>
          )
        )}
      </div>
      <div className="mt-4 flex-1">
        {recent.error && <p className="text-sm text-red-600">{recent.error}</p>}
        {recent.loading && !recent.data && <div className="shimmer h-24 rounded-lg" />}
        {recent.data?.length === 0 && (
          <p className="text-sm text-slate-500">Aucune modification enregistrée pour l'instant.</p>
        )}
        {!!recent.data?.length && events.length === 0 && (
          <p className="text-sm text-slate-500">Aucun événement pour ce filtre.</p>
        )}
        {shown.length > 0 && <Timeline events={shown} />}
        {paged && events.length > PAGE && (
          <div className="mt-4">
            <NumberedPager
              page={page}
              pageSize={PAGE}
              total={events.length}
              onPage={setPage}
              noun="événements"
              label="Pagination de l'historique des règles"
            />
          </div>
        )}
      </div>
      {all && (
        <Dialog title="Historique complet des règles" onClose={() => setAll(false)} width="max-w-xl">
          <div className="max-h-[60vh] overflow-y-auto pr-1">
            {full.loading && !full.data && <div className="shimmer h-40 rounded-lg" />}
            {full.data && <Timeline events={full.data} />}
          </div>
        </Dialog>
      )}
    </section>
  );
}
