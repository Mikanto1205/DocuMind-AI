import { Clock3 } from "lucide-react";
import {
  CartesianGrid,
  LabelList,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Granularity } from "@/features/insights/types";
import { bucketLabel, GRANULARITY_LABEL, pct } from "@/features/insights/components/report/reportUtils";

const PRECISION = "#3b82f6";
const CORRECTS = "#f59e0b";

interface Point {
  debut: string;
  precision: number | null;
  taux_corrects?: number | null;
  documents?: number;
  valeurs?: number;
}

/** Valeur du dernier point, affichée à droite de la courbe comme dans le rapport de référence. */
function lastLabel(count: number, color: string) {
  return function Label(props: { x?: number | string; y?: number | string; index?: number; value?: unknown }) {
    if (props.index !== count - 1 || typeof props.value !== "number") return null;
    const x = Number(props.x);
    const y = Number(props.y);
    return (
      <g>
        <rect x={x + 8} y={y - 11} width={46} height={22} rx={11} fill={color} fillOpacity={0.12} />
        <text x={x + 31} y={y + 4} textAnchor="middle" fontSize={12} fontWeight={600} fill={color}>
          {`${Math.round(props.value)} %`}
        </text>
      </g>
    );
  };
}

/** Courbes de précision (et de documents corrects) par période successive ; une période sans document est omise. */
export function TrendChart({
  points,
  granularity,
  height = 240,
}: {
  points: Point[];
  granularity: Granularity;
  height?: number | "100%";
}) {
  const rows = points.map((p) => ({ ...p, label: bucketLabel(p.debut, granularity) }));
  const values = rows.flatMap((p) => [p.precision, p.taux_corrects]).filter((v): v is number => typeof v === "number");
  const floor = values.length ? Math.max(0, Math.floor((Math.min(...values) - 5) / 10) * 10) : 0;
  const step = 100 - floor > 50 ? 20 : 10;
  const ticks = Array.from({ length: Math.floor((100 - floor) / step) + 1 }, (_, i) => 100 - i * step).reverse();
  const withCorrects = rows.some((p) => p.taux_corrects !== undefined);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} margin={{ top: 16, right: 60, left: -8, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
        <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#475569" }} tickLine={false} minTickGap={12} />
        <YAxis
          domain={[Math.min(floor, ticks[0]), 100]}
          ticks={ticks}
          tickFormatter={(v) => `${v}%`}
          tick={{ fontSize: 11, fill: "#64748b" }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          formatter={(v, name) => [typeof v === "number" ? pct(v) : "Non mesuré", name]}
          labelFormatter={(label, payload) => {
            const p = payload?.[0]?.payload as Point | undefined;
            const n = p?.documents ?? p?.valeurs;
            return n === undefined
              ? label
              : `${label} · ${n} ${p?.documents !== undefined ? "document(s)" : "valeur(s)"}`;
          }}
        />
        <Legend verticalAlign="top" align="right" iconType="circle" height={28} wrapperStyle={{ fontSize: 12 }} />
        <Line
          type="monotone"
          dataKey="precision"
          name="Précision"
          stroke={PRECISION}
          strokeWidth={2.5}
          dot={{ r: 4, fill: "#fff", strokeWidth: 2 }}
          activeDot={{ r: 6 }}
          connectNulls
          isAnimationActive={false}
        >
          <LabelList dataKey="precision" content={lastLabel(rows.length, PRECISION)} />
        </Line>
        {withCorrects && (
          <Line
            type="monotone"
            dataKey="taux_corrects"
            name="Documents corrects"
            stroke={CORRECTS}
            strokeWidth={2.5}
            dot={{ r: 4, fill: "#fff", strokeWidth: 2 }}
            activeDot={{ r: 6 }}
            connectNulls
            isAnimationActive={false}
          >
            <LabelList dataKey="taux_corrects" content={lastLabel(rows.length, CORRECTS)} />
          </Line>
        )}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Carte « Évolution de la qualité » : s'adapte à la période (pas par jour, semaine ou mois). */
export function QualityTrend({ points, granularity }: { points: Point[]; granularity: Granularity }) {
  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-2">
        <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <Clock3 size={20} className="text-blue-600" />
          Évolution de la qualité
        </h3>
        <p className="text-sm text-slate-500">
          Suivre la précision et les documents corrects au fil de la période ({GRANULARITY_LABEL[granularity]}).
        </p>
      </div>
      {points.length === 0 ? (
        <p className="flex flex-1 items-center justify-center rounded-lg bg-slate-50 p-6 text-center text-sm text-slate-500">
          Aucun document validé sur la période : pas de courbe à afficher.
        </p>
      ) : (
        <div className="flex min-h-[260px] flex-1 flex-col">
          <div className="min-h-[240px] flex-1">
            <TrendChart points={points} granularity={granularity} height="100%" />
          </div>
          {points.length === 1 && (
            <p className="text-xs text-slate-400">Une seule période contient des documents validés.</p>
          )}
        </div>
      )}
    </div>
  );
}
