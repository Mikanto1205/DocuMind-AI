import { useState } from "react";
import { CheckCircle2, CircleDot, Clock, Info, XCircle, type LucideIcon } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import type { Improvement } from "@/features/insights/types";
import { fmtDate } from "@/shared/utils";

const STATUS: Record<Improvement["statut"], [LucideIcon, string, string]> = {
  appliquee: [CheckCircle2, "text-emerald-600", "Appliquée"],
  mesuree: [Info, "text-blue-600", "Mesure"],
  refusee: [XCircle, "text-slate-400", "Refusée"],
  echec: [XCircle, "text-red-600", "Échec"],
};
const SHORT = 5;
const LONG = 30;

function relative(iso: string) {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 60) return `il y a ${Math.max(1, minutes)} min`;
  if (minutes < 60 * 24) return `il y a ${Math.round(minutes / 60)} h`;
  return `il y a ${Math.round(minutes / 1440)} j`;
}

/** Journal des évolutions réelles : décisions sur les règles et le jeu de référence, évaluations du modèle. */
export function RecentImprovements() {
  const [all, setAll] = useState(false);
  const { data, loading, error } = useFetch<Improvement[]>("/insights/learning/improvements", {
    limit: all ? LONG : SHORT,
  });

  return (
    <div className="flex h-full flex-col bg-white rounded-xl border border-slate-200 shadow-sm p-5">
      {/* En-tête */}
      <div className="mb-4 flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900 text-lg">
          <Clock size={18} className="text-blue-600" />
          Dernières améliorations
        </h3>
        {data && (data.length >= SHORT || all) && (
          <button
            type="button"
            className="text-xs font-medium text-blue-600 hover:underline"
            onClick={() => setAll(!all)}
          >
            {all ? "Réduire" : "Voir tout"}
          </button>
        )}
      </div>

      {/* États */}
      {error && <p className="text-sm text-red-600">{error}</p>}
      {loading && !data && <div className="shimmer h-32 rounded-lg" />}
      {data?.length === 0 && (
        <p className="rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
          Aucune évolution enregistrée : règles acceptées, exemples de référence et évaluations apparaîtront ici.
        </p>
      )}

      {/* Liste */}
      <ul className="space-y-4 overflow-y-auto pr-1 xl:min-h-[12rem] xl:grow xl:basis-0">
        {data?.map((i, n) => {
          const [Icon, tone, label] = STATUS[i.statut] ?? [CircleDot, "text-slate-500", i.statut];
          return (
            <li key={`${i.date}-${n}`} className="flex items-start gap-3">
              {/* Icône de statut */}
              <div
                className={`mt-0.5 shrink-0 rounded-full p-1 ${
                  i.statut === "appliquee"
                    ? "bg-emerald-50"
                    : i.statut === "mesuree"
                      ? "bg-blue-50"
                      : i.statut === "echec"
                        ? "bg-red-50"
                        : "bg-slate-50"
                }`}
              >
                <Icon size={14} className={tone} aria-label={label} />
              </div>

              {/* Contenu */}
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-slate-800 line-clamp-1">
                  {i.titre}
                  {i.titre !== i.categorie && <span className="font-normal text-slate-500"> · {i.categorie}</span>}
                </p>
                {i.description && <p className="text-xs text-slate-500 line-clamp-2 mt-0.5">{i.description}</p>}
                <p className="text-[10px] text-slate-400 mt-1">
                  {i.origine} · {label}
                </p>
              </div>

              {/* Date relative */}
              <time className="shrink-0 text-[10px] text-slate-400 mt-1" dateTime={i.date} title={fmtDate(i.date)}>
                {relative(i.date)}
              </time>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
