import { CheckCircle2, Info, Star, TrendingDown, TrendingUp } from "lucide-react";
import type { EvaluationReport } from "@/features/insights/types";
import { bucketLabel, pct, pts } from "@/features/insights/components/report/reportUtils";

type Trend = EvaluationReport["evolution"];
type Point = Trend["points"][number];

const delta = (a: number | null, b: number | null) => (a === null || b === null ? null : Math.round((b - a) * 10) / 10);

/** Synthèse de la courbe « Évolution de la qualité » : écart de précision entre la première et la dernière
 * période du graphique (en points, pas une somme de mesures). Moins de deux périodes : non mesurable. */
export function GlobalImprovement({ trend }: { trend: Trend }) {
  const measured = trend.points.filter((p): p is Point & { precision: number } => p.precision !== null);
  const first = measured[0];
  const last = measured[measured.length - 1];
  const v = measured.length >= 2 ? delta(first.precision, last.precision) : null;
  const corrects = measured.length >= 2 ? delta(first.taux_corrects, last.taux_corrects) : null;
  const down = v !== null && v < 0;
  const up = v !== null && v > 0;
  const tone = down ? "text-orange-600" : up ? "text-emerald-600" : "text-slate-700";
  const Arrow = down ? TrendingDown : TrendingUp;
  const label = (p: Point) => bucketLabel(p.debut, trend.granularite).toLowerCase();

  return (
    <div
      className={`flex h-full flex-col rounded-xl border p-5 shadow-sm ${
        down ? "border-orange-200 bg-orange-50/60" : "border-emerald-200 bg-emerald-50/60"
      }`}
    >
      <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
        <Star size={20} className={down ? "fill-orange-500 text-orange-500" : "fill-emerald-500 text-emerald-500"} />
        Amélioration globale
      </h3>
      <p className="text-sm text-slate-500">Sur la courbe de précision de la période.</p>

      <div className="flex flex-1 flex-col items-center justify-center py-6 text-center">
        {v === null ? (
          <>
            <Info size={22} className="mb-2 text-slate-400" />
            <p className="text-3xl font-bold text-slate-400">Non mesurable</p>
            <p className="mt-2 max-w-xs text-sm text-slate-500">
              Il faut au moins deux périodes contenant des documents validés. Élargissez la période pour mesurer une
              évolution.
            </p>
          </>
        ) : (
          <>
            <p className={`flex items-center gap-3 font-bold ${tone}`}>
              <span className="text-5xl tabular-nums">{pts(v).replace(/ pts?$/, "")}</span>
              <span className="text-3xl">{Math.abs(v) <= 1 ? "point" : "points"}</span>
              <Arrow size={34} />
            </p>
            <p className="mt-3 text-sm text-slate-600">
              Précision : {pct(first.precision)} <span className="text-slate-400">({label(first)})</span> →{" "}
              {pct(last.precision)} <span className="text-slate-400">({label(last)})</span>
            </p>
          </>
        )}
      </div>

      {v !== null && (
        <div
          className={`space-y-2 border-t pt-4 text-sm text-slate-700 ${down ? "border-orange-200" : "border-emerald-200"}`}
        >
          <p className="flex items-start gap-2">
            <CheckCircle2 size={18} className={`mt-0.5 shrink-0 ${down ? "text-orange-500" : "text-emerald-600"}`} />
            <span>
              {up
                ? "Les extractions sont plus justes en fin de période qu'au début."
                : down
                  ? "La précision a reculé sur la période : consultez les champs les plus problématiques."
                  : "La précision est stable sur la période."}
            </span>
          </p>
          <p className="pl-6 text-xs text-slate-500">
            {corrects !== null && <>Documents corrects : {pts(corrects)} · </>}
            {first.documents} document(s) au début, {last.documents} à la fin.
          </p>
        </div>
      )}
    </div>
  );
}
