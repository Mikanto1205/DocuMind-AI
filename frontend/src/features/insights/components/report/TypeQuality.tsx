import { ArrowRight, PieChart } from "lucide-react";
import type { TypeQuality as TypeRow } from "@/features/insights/types";
import { pct, precisionTone, typeIcon } from "@/features/insights/components/report/reportUtils";
import { typeLabel } from "@/shared/utils";

/** Précision par type de document : barres proportionnelles à la précision réelle, clic = vue détaillée. */
export function TypeQuality({ rows, onOpen }: { rows: TypeRow[]; onOpen: (docType: string) => void }) {
  // Le détail s'ouvre par défaut sur le type le moins précis : c'est celui qui demande de l'attention
  const weakest = [...rows].sort((a, b) => (a.precision ?? 101) - (b.precision ?? 101))[0];

  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4">
        <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <PieChart size={20} className="text-blue-600" />
          Qualité par type de document
        </h3>
        <p className="text-sm text-slate-500">Performance détaillée par catégorie.</p>
      </div>

      {rows.length === 0 ? (
        <p className="flex flex-1 items-center justify-center rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
          Aucun document validé sur ces filtres.
        </p>
      ) : (
        <ul className="-mr-2 max-h-[18rem] flex-1 space-y-1 overflow-y-auto pr-2 xl:max-h-none xl:min-h-[14rem] xl:basis-0">
          {rows.map((t) => {
            const [Icon, tone] = typeIcon(t.doc_type);
            return (
              <li key={t.doc_type}>
                <button
                  type="button"
                  onClick={() => onOpen(t.doc_type)}
                  className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left transition hover:bg-slate-50"
                  title={`${t.documents} document(s) évalué(s) · ${t.valeurs} champ(s) · ${t.erreurs} erreur(s)`}
                >
                  <span className={`shrink-0 rounded-md p-1.5 ${tone}`}>
                    <Icon size={15} />
                  </span>
                  {/* Nom et pourcentage sur une ligne, barre pleine largeur dessous : lisible même en colonne étroite */}
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="min-w-0 truncate text-sm text-slate-800">
                        {typeLabel(t.doc_type, t.label)}
                        <span className="text-[11px] text-slate-400"> · {t.documents} doc(s)</span>
                      </span>
                      <span className="shrink-0 text-sm font-semibold tabular-nums text-slate-800">
                        {pct(t.precision)}
                      </span>
                    </span>
                    <span className="mt-1.5 block h-2 overflow-hidden rounded-full bg-slate-100">
                      <span
                        className={`block h-full rounded-full ${precisionTone(t.precision)}`}
                        style={{ width: `${t.precision ?? 0}%` }}
                      />
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {weakest && (
        <div className="mt-4 flex justify-end">
          <button
            type="button"
            onClick={() => onOpen(weakest.doc_type)}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50"
          >
            Voir le détail
            <ArrowRight size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
