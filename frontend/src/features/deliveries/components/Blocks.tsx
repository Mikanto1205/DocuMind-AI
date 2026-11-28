import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BarChart3,
  Clock,
  ExternalLink,
  Gauge,
  Handshake,
  PackageSearch,
  ShieldCheck,
  TimerReset,
} from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Dialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { Box, Empty, LevelBadge } from "@/features/purchases/components/shared";
import type { DeliveryAnomaly, DeliveryOverview, DeliveryRow } from "@/features/deliveries/types";
import { day, days, FLOW, periodLabel } from "@/features/deliveries/format";

const PAGE = 4;
const pct = (n: number, total: number) => (total ? Math.round((100 * n) / total) : 0);
const rate = (n: number | null | undefined) =>
  n === null || n === undefined ? null : `${n.toLocaleString("fr-FR")} %`;
const dayDiff = (a: string, b: string) =>
  Math.round((new Date(`${a}T00:00:00`).getTime() - new Date(`${b}T00:00:00`).getTime()) / 86_400_000);

/* ------------------------------------------------------------------ 1. Vue d'ensemble */

function Kpi({
  icon,
  tone,
  label,
  value,
  help,
  delta,
}: {
  icon: ReactNode;
  tone: string;
  label: string;
  value: string;
  help: string;
  delta?: string | null;
}) {
  const muted = value === "Non mesurable";
  return (
    <div className="card flex min-w-0 items-start gap-3 p-4 fit:p-3">
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`}>{icon}</span>
      <div className="min-w-0">
        <p className="text-sm text-slate-600">{label}</p>
        <p
          className={
            muted ? "py-1 text-base font-semibold text-slate-500" : "text-2xl font-bold tabular-nums text-slate-900"
          }
        >
          {value}
        </p>
        <p className="text-xs text-slate-500">{help}</p>
        {delta && <p className="mt-0.5 text-xs text-slate-600">{delta}</p>}
      </div>
    </div>
  );
}

/** Écart avec la période précédente de même durée (absent pour « Tout »). */
function delta(now: number | null, before: number | null | undefined, unit = "") {
  if (now === null || before === null || before === undefined) return null;
  const d = Math.round((now - before) * 10) / 10;
  if (d === 0) return "Identique à la période précédente";
  return `${d > 0 ? "+" : ""}${d.toLocaleString("fr-FR")}${unit} par rapport à la période précédente`;
}

export function OverviewBlock({ data }: { data: DeliveryOverview }) {
  const k = data.kpis;
  const p = k.previous;
  const onTime = data.delays.on_time_rate;
  return (
    <section aria-label="Vue d'ensemble" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <Kpi
        icon={<PackageSearch size={22} />}
        tone="bg-blue-50 text-blue-600"
        label="Livraisons analysées"
        value={String(data.rows.length)}
        help="Entrantes et sortantes, selon les filtres"
        delta={delta(data.rows.length, p?.total)}
      />
      <Kpi
        icon={<Gauge size={22} />}
        tone="bg-emerald-50 text-emerald-600"
        label="Taux de livraison à temps"
        value={rate(onTime) ?? "Non mesurable"}
        help={
          data.delays.planned
            ? `Sur ${data.delays.planned} livraison(s) avec date prévue`
            : "Aucune date de livraison prévue sur les documents"
        }
        delta={delta(onTime, p?.on_time_rate, " pt")}
      />
      <Kpi
        icon={<Clock size={22} />}
        tone="bg-amber-50 text-amber-600"
        label="Livraisons en retard"
        value={String(k.late)}
        help="Retard constaté ou reliquat non livré à l'échéance"
        delta={delta(k.late, p?.late)}
      />
      <Kpi
        icon={<AlertTriangle size={22} />}
        tone="bg-red-50 text-red-600"
        label="Anomalies détectées"
        value={String(k.anomalies)}
        help="Quantités, délais, conformité, documents"
        delta={delta(k.anomalies, p?.anomalies)}
      />
    </section>
  );
}

/* ------------------------------------------------------------------ 2. Performance des livraisons */

function Stat({ label, value, help }: { label: string; value: string | null; help: string }) {
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2">
      <p className="text-xs text-slate-500">{label}</p>
      {value === null ? (
        <p className="text-sm font-medium text-slate-500">Non mesurable</p>
      ) : (
        <p className="text-lg font-bold tabular-nums text-slate-900">{value}</p>
      )}
      <p className="text-[11px] text-slate-500">{help}</p>
    </div>
  );
}

export function PerformanceBlock({ data, className = "" }: { data: DeliveryOverview; className?: string }) {
  const { unit, series } = data.evolution;
  const incoming = data.rows.filter((r) => r.flow === "entrante").length;
  const outgoing = data.rows.length - incoming;
  const total = incoming + outgoing;
  const d = data.delays;
  const step = unit === "day" ? "jour" : unit === "week" ? "semaine" : "mois";
  return (
    <Box
      scroll
      className={className}
      icon={<BarChart3 size={18} className="text-blue-600" aria-hidden />}
      title="Performance des livraisons"
    >
      <div className="mt-3 grid gap-5 lg:grid-cols-3">
        <div className="min-w-0 lg:col-span-2">
          {total ? (
            <div className="h-60 fit:h-44">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={series} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="period"
                    tickFormatter={(v) => periodLabel(String(v), unit)}
                    tick={{ fontSize: 11, fill: "#64748b" }}
                    minTickGap={12}
                  />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#64748b" }} width={32} />
                  <Tooltip labelFormatter={(v) => periodLabel(String(v), unit)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="entrantes" name="Entrantes" stackId="v" fill="#4f46e5" isAnimationActive={false} />
                  <Bar
                    dataKey="sortantes"
                    name="Sortantes"
                    stackId="v"
                    fill="#0891b2"
                    radius={[3, 3, 0, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty>Aucune livraison datée sur la période.</Empty>
          )}
          <p className="mt-1 text-xs text-slate-500">
            Livraisons par {step}, selon la date de livraison (à défaut, la date du document).
          </p>
        </div>
        <div className="space-y-4">
          <div>
            <p className="text-xs font-semibold uppercase text-slate-500">Volumes sur la période</p>
            {(
              [
                ["Entrantes", incoming, "#4f46e5"],
                ["Sortantes", outgoing, "#0891b2"],
              ] as const
            ).map(([label, n, color]) => (
              <div key={label} className="mt-2 text-sm">
                <div className="flex justify-between gap-2">
                  <span className="text-slate-700">{label}</span>
                  <span className="tabular-nums text-slate-600">
                    {n} · {pct(n, total)} %
                  </span>
                </div>
                <div className="mt-1 h-2 rounded-full bg-slate-100" aria-hidden>
                  <div className="h-2 rounded-full" style={{ width: `${pct(n, total)}%`, background: color }} />
                </div>
              </div>
            ))}
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-slate-500">Respect des délais</p>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <Stat label="À temps" value={rate(d.on_time_rate)} help="Date réelle ≤ date prévue" />
              <Stat
                label="Délai moyen"
                value={d.lead_time === null ? null : days(d.lead_time)}
                help="De l'expédition à la livraison"
              />
              <Stat label="En retard" value={String(d.late)} help="Retards et reliquats échus" />
              <Stat
                label="Retard moyen"
                value={d.late_average === null ? null : days(d.late_average)}
                help="Pour les livraisons en retard"
              />
            </div>
          </div>
        </div>
      </div>
    </Box>
  );
}

/* ------------------------------------------------------------------ 3. Qualité et conformité */

const DOC_ISSUES: Record<string, string> = {
  non_conforme: "Réception non conforme",
  reserve: "Réception avec réserves",
  endommage: "Marchandises endommagées",
  fournisseur_inconnu: "Fournisseur mal identifié",
  doublon: "Document importé en double",
  nif_partage: "NIF partagé entre fournisseurs",
  livraison_sans_commande: "Livraison sans bon de commande",
};

export function QualityBlock({ data, className = "" }: { data: DeliveryOverview; className?: string }) {
  const rows = data.rows;
  const n = rows.length;
  const count = (c: DeliveryRow["control"]) => rows.filter((r) => r.control === c).length;
  const ok = count("conforme");
  const gap = count("ecart");
  const check = count("a_verifier");
  const lines = rows.flatMap((r) => r.lines.filter((l) => l.ordered !== null && l.delivered !== null));
  const short = lines.filter((l) => l.delivered! < l.ordered!).length;
  const excess = lines.filter((l) => l.delivered! > l.ordered!).length;
  const partial = rows.filter((r) => r.status === "partielle").length;
  const issues = Object.entries(
    data.anomalies.reduce<Record<string, number>>((m, a) => {
      if (DOC_ISSUES[a.type]) m[a.type] = (m[a.type] ?? 0) + 1;
      return m;
    }, {}),
  );
  const missing = data.reconciliation.types.filter((t) => t.missing);

  return (
    <Box
      scroll
      className={className}
      icon={<ShieldCheck size={18} className="text-emerald-600" aria-hidden />}
      title="Qualité et conformité"
    >
      {n === 0 ? (
        <Empty>Aucune livraison sur la période.</Empty>
      ) : (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <div className="rounded-lg bg-emerald-50 px-3 py-2">
              <p className="text-xs text-emerald-800">Livraisons conformes</p>
              <p className="text-2xl font-bold tabular-nums text-emerald-900">{pct(ok, n)} %</p>
              <p className="text-[11px] text-emerald-800">
                {ok} sur {n}
              </p>
            </div>
            <div className="rounded-lg bg-red-50 px-3 py-2">
              <p className="text-xs text-red-800">Livraisons non conformes</p>
              <p className="text-2xl font-bold tabular-nums text-red-900">{pct(gap, n)} %</p>
              <p className="text-[11px] text-red-800">
                {gap} sur {n}
                {check ? ` · ${check} à vérifier` : ""}
              </p>
            </div>
          </div>
          <div className="mt-3 flex h-2.5 overflow-hidden rounded-full bg-slate-100" aria-hidden>
            <div className="bg-emerald-500" style={{ width: `${pct(ok, n)}%` }} />
            <div className="bg-amber-400" style={{ width: `${pct(check, n)}%` }} />
            <div className="bg-red-500" style={{ width: `${pct(gap, n)}%` }} />
          </div>
          <p className="mt-1 text-[11px] text-slate-500">
            Vert : conformes · Orange : à vérifier (contrôle incomplet ou point mineur) · Rouge : écart détecté
          </p>

          <dl className="mt-3 grid grid-cols-3 gap-2 text-sm">
            <div className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">Quantités manquantes</dt>
              <dd className="text-lg font-bold tabular-nums">{short}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">Quantités excédentaires</dt>
              <dd className="text-lg font-bold tabular-nums">{excess}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">Partiellement réceptionnées</dt>
              <dd className="text-lg font-bold tabular-nums">{partial}</dd>
            </div>
          </dl>
          <p className="mt-1 text-[11px] text-slate-500">
            Écarts comptés par article, sur {lines.length} article(s) dont la quantité commandée et livrée est lisible.
          </p>

          <p className="mt-3 text-xs font-semibold uppercase text-slate-500">Problèmes relevés dans les documents</p>
          {issues.length || missing.length ? (
            <ul className="mt-1 divide-y divide-slate-100 text-sm">
              {issues.map(([type, c]) => (
                <li key={type} className="flex justify-between gap-2 py-1.5">
                  <span>{DOC_ISSUES[type]}</span>
                  <span className="tabular-nums text-slate-600">{c}</span>
                </li>
              ))}
              {missing.map((t) => (
                <li key={t.key} className="flex justify-between gap-2 py-1.5">
                  <span>
                    {t.label} manquant
                    {t.cited_not_imported ? (
                      <span className="text-xs text-slate-500"> (dont {t.cited_not_imported} cité, non importé)</span>
                    ) : null}
                  </span>
                  <span className="tabular-nums text-slate-600">{t.missing}</span>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>Aucun problème de conformité relevé dans les documents.</Empty>
          )}
        </>
      )}
    </Box>
  );
}

/* ------------------------------------------------------------------ 4. Performance des partenaires */

interface Partner {
  name: string;
  deliveries: number;
  timed: number;
  onTime: number;
  late: number;
  leads: number[];
}

function partners(rows: DeliveryRow[], by: "party" | "carrier"): Partner[] {
  const map = new Map<string, Partner>();
  for (const r of rows) {
    const name = r[by];
    if (!name) continue;
    const p = map.get(name) ?? { name, deliveries: 0, timed: 0, onTime: 0, late: 0, leads: [] };
    p.deliveries += 1;
    if (r.planned && r.actual) {
      p.timed += 1;
      if (r.actual <= r.planned) p.onTime += 1;
    }
    if (r.late_days !== null) p.late += 1;
    if (r.shipped && r.actual && r.actual >= r.shipped) p.leads.push(dayDiff(r.actual, r.shipped));
    map.set(name, p);
  }
  const score = (p: Partner) => (p.timed ? p.onTime / p.timed : -1);
  return [...map.values()].sort(
    (a, b) => score(b) - score(a) || b.deliveries - a.deliveries || a.name.localeCompare(b.name),
  );
}

export function PartnersBlock({ data, className = "" }: { data: DeliveryOverview; className?: string }) {
  const [by, setBy] = useState<"party" | "carrier">("party");
  const [page, setPage] = useState(1);
  const list = useMemo(() => partners(data.rows, by), [data.rows, by]);
  const measured = list.some((p) => p.timed);
  useEffect(() => setPage(1), [by, data.rows]);

  return (
    <Box
      scroll
      className={className}
      icon={<Handshake size={18} className="text-blue-600" aria-hidden />}
      title="Performance des partenaires"
    >
      <div className="mt-3">
        <div className="flex flex-wrap gap-1" role="group" aria-label="Partenaires évalués">
          {(
            [
              ["party", "Fournisseurs et clients"],
              ["carrier", "Transporteurs"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={by === k}
              onClick={() => setBy(k)}
              className={`chip !py-1 text-xs ${by === k ? "chip-on" : ""}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {list.length === 0 ? (
        <Empty>
          {by === "carrier"
            ? "Aucun transporteur indiqué sur les documents de la période."
            : "Aucun fournisseur ou client identifié sur la période."}
        </Empty>
      ) : (
        <table className="mt-3 w-full table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="th !px-2 w-[40%] sm:w-[34%]">{by === "carrier" ? "Transporteur" : "Partenaire"}</th>
              <th className="th !px-2 w-[16%] text-right">Livraisons</th>
              <th className="th !px-2 w-[18%] text-right">À temps</th>
              <th className="th !px-2 w-[14%] text-right">Retards</th>
              <th className="hidden sm:table-cell th !px-2 w-[18%] text-right">Délai moyen</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {list.slice((page - 1) * PAGE, page * PAGE).map((p) => (
              <tr key={p.name}>
                <td className="td !px-2 !py-2">
                  <span className="block truncate font-medium" title={p.name}>
                    {p.name}
                  </span>
                </td>
                <td className="td !px-2 !py-2 text-right tabular-nums">{p.deliveries}</td>
                <td className="td !px-2 !py-2 text-right tabular-nums">
                  {p.timed ? `${pct(p.onTime, p.timed)} %` : <span className="text-xs text-slate-500">Non mesuré</span>}
                </td>
                <td className="td !px-2 !py-2 text-right tabular-nums">{p.late}</td>
                <td className="hidden sm:table-cell td !px-2 !py-2 text-right tabular-nums">
                  {p.leads.length ? (
                    days(Math.round((10 * p.leads.reduce((s, x) => s + x, 0)) / p.leads.length) / 10)
                  ) : (
                    <span className="text-xs text-slate-500">Non mesuré</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {list.length > PAGE && (
        <div className="mt-3">
          <NumberedPager
            page={page}
            pageSize={PAGE}
            total={list.length}
            onPage={setPage}
            noun="partenaires"
            label="Pagination des partenaires"
          />
        </div>
      )}
      <p className="mt-auto pt-2 text-xs text-slate-500">
        {measured
          ? "Classement par taux de livraison à temps, puis par nombre de livraisons."
          : "Pas de classement : aucune date de livraison prévue sur les documents. Liste par nombre de livraisons."}{" "}
        Délai moyen mesuré seulement quand les dates d'expédition et de livraison sont écrites.
      </p>
    </Box>
  );
}

/* ------------------------------------------------------------------ 5. Anomalies et points de vigilance */

const CATEGORIES: [string, string, (t: string) => boolean][] = [
  ["retard", "Retards", (t) => t === "retard"],
  ["manque", "Quantités manquantes", (t) => t === "livraison_partielle" || t === "ecart_quantite"],
  ["excedent", "Quantités excédentaires", (t) => t === "livraison_excedentaire"],
  ["endommage", "Marchandises endommagées", (t) => t === "endommage"],
  ["justificatif", "Sans justificatif", (t) => t.includes("sans_") || t === "facture_absente"],
];
const category = (t: string) => CATEGORIES.find(([, , test]) => test(t))?.[0] ?? "incoherence"; // le reste : incohérences entre documents
const ALL_CATEGORIES: [string, string][] = [
  ...CATEGORIES.map(([k, l]) => [k, l] as [string, string]),
  ["incoherence", "Incohérences entre documents"],
];

/** Détail d'une anomalie avec ses documents justificatifs (lecture seule). */
function AnomalyDetail({ anomaly, onClose }: { anomaly: DeliveryAnomaly; onClose: () => void }) {
  return (
    <Dialog title={anomaly.type_label} onClose={onClose}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <LevelBadge level={anomaly.level} />
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${FLOW[anomaly.flow].tone}`}>
          Livraison {FLOW[anomaly.flow].label.toLowerCase()}
        </span>
        <span className="text-slate-500">
          {anomaly.reference} · {anomaly.party ?? "Tiers non identifié"} · {day(anomaly.date)}
        </span>
      </div>
      <p className="mt-3 text-sm text-slate-700">{anomaly.description}</p>
      {(anomaly.values.length > 0 || anomaly.gap) && (
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
          {anomaly.values.map((v) => (
            <div key={v.label} className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-xs text-slate-500">{v.label}</dt>
              <dd className="font-semibold text-slate-900">{v.value}</dd>
            </div>
          ))}
          {anomaly.gap && (
            <div className="rounded-lg bg-red-50 px-3 py-2">
              <dt className="text-xs text-red-700">Écart constaté</dt>
              <dd className="font-semibold text-red-800">{anomaly.gap}</dd>
            </div>
          )}
        </dl>
      )}
      <p className="mt-3 text-xs font-semibold uppercase text-slate-500">Documents justificatifs</p>
      <ul className="mt-1 space-y-1 text-sm">
        {anomaly.documents.map((d) => (
          <li key={d.id}>
            <Link to={`/documents/${d.id}`} className="inline-flex items-center gap-1 text-blue-700 hover:underline">
              <ExternalLink size={13} aria-hidden />
              {d.kind} : {d.filename}
            </Link>
          </li>
        ))}
      </ul>
    </Dialog>
  );
}

export function AnomaliesBlock({ data, className = "" }: { data: DeliveryOverview; className?: string }) {
  const [filter, setFilter] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<DeliveryAnomaly | null>(null);
  const counts = data.anomalies.reduce<Record<string, number>>((m, a) => {
    const c = category(a.type);
    m[c] = (m[c] ?? 0) + 1;
    return m;
  }, {});
  const list = filter ? data.anomalies.filter((a) => category(a.type) === filter) : data.anomalies;
  useEffect(() => setPage(1), [filter, data.anomalies]);

  return (
    <Box
      scroll
      className={className}
      icon={<TimerReset size={18} className="text-red-600" aria-hidden />}
      title={`Anomalies et points de vigilance (${data.anomalies.length})`}
    >
      {data.anomalies.length === 0 ? (
        <Empty>Aucune anomalie de livraison sur la période.</Empty>
      ) : (
        <>
          <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Type d'anomalie">
            <button
              type="button"
              aria-pressed={filter === null}
              onClick={() => setFilter(null)}
              className={`chip !py-1 text-xs ${filter === null ? "chip-on" : ""}`}
            >
              Toutes ({data.anomalies.length})
            </button>
            {ALL_CATEGORIES.map(([k, label]) => (
              <button
                key={k}
                type="button"
                aria-pressed={filter === k}
                disabled={!counts[k]}
                onClick={() => setFilter(k)}
                className={`chip !py-1 text-xs disabled:cursor-not-allowed disabled:opacity-50 ${filter === k ? "chip-on" : ""}`}
              >
                {label} ({counts[k] ?? 0})
              </button>
            ))}
          </div>
          <ul className="mt-3 grid grid-cols-1 gap-2 lg:grid-cols-2 fit:grid-cols-1 2xl:fit:grid-cols-2">
            {list.slice((page - 1) * PAGE, page * PAGE).map((a, i) => (
              <li key={`${a.type}-${a.reference}-${i}`} className="min-w-0">
                <button
                  type="button"
                  onClick={() => setOpen(a)}
                  className="flex h-full w-full items-start gap-3 rounded-lg border border-slate-100 p-3 text-left hover:bg-slate-50"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-900">{a.type_label}</p>
                    <p className="truncate text-xs text-slate-500">
                      {a.reference} · {a.party ?? "Tiers non identifié"} · {day(a.date)}
                    </p>
                    <p className="mt-1 line-clamp-2 text-xs text-slate-600">{a.description}</p>
                  </div>
                  <LevelBadge level={a.level} />
                </button>
              </li>
            ))}
          </ul>
          {list.length > PAGE && (
            <div className="mt-3">
              <NumberedPager
                page={page}
                pageSize={PAGE}
                total={list.length}
                onPage={setPage}
                noun="anomalies"
                label="Pagination des anomalies de livraison"
              />
            </div>
          )}
        </>
      )}
      {open && <AnomalyDetail anomaly={open} onClose={() => setOpen(null)} />}
    </Box>
  );
}
