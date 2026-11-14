import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ReactNode } from "react";
import type { EvaluationReport, FieldDetail, ReportParams } from "@/features/insights/types";
import { ReportModal } from "@/features/insights/components/report/ReportModal";
import { Evolution, StatusBadge } from "@/features/insights/components/report/ProblemFields";
import { TrendChart } from "@/features/insights/components/report/QualityTrend";
import { pct, precisionTone, typeIcon } from "@/features/insights/components/report/reportUtils";
import { useFetch } from "@/shared/hooks/useFetch";
import { humanize, typeLabel } from "@/shared/utils";

function Figure({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-bold tabular-nums text-slate-900">{value}</p>
      {hint && <p className="mt-0.5 text-[11px] text-slate-400">{hint}</p>}
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 p-4">
      <h4 className="mb-3 text-sm font-semibold text-slate-800">{title}</h4>
      {children}
    </section>
  );
}

function Loading({ error }: { error: string | null }) {
  return error ? <p className="text-sm text-red-600">{error}</p> : <div className="shimmer h-64 rounded-xl" />;
}

/** Vue détaillée d'un type : le rapport complet recalculé pour ce seul type, avec les mêmes période et configuration. */
export function TypeDetail({
  docType,
  types,
  params,
  onType,
  onField,
  onClose,
}: {
  docType: string;
  types: { doc_type: string; label: string | null }[];
  params: ReportParams;
  onType: (t: string) => void;
  onField: (f: string) => void;
  onClose: () => void;
}) {
  const { data, error } = useFetch<EvaluationReport>("/insights/evaluation/report", { ...params, doc_type: docType });
  const label = typeLabel(docType, types.find((t) => t.doc_type === docType)?.label);
  const [Icon, tone] = typeIcon(docType);
  const k = data?.indicateurs;
  const errorsByField = (data?.champs ?? [])
    .filter((f) => f.erreurs > 0)
    .sort((a, b) => b.erreurs - a.erreurs)
    .map((f) => ({ champ: humanize(f.champ), erreurs: f.erreurs, cle: f.champ }));

  return (
    <ReportModal
      onClose={onClose}
      title={
        <span className="flex items-center gap-2">
          <span className={`rounded-md p-1.5 ${tone}`}>
            <Icon size={16} />
          </span>
          Qualité · {label}
        </span>
      }
      subtitle={
        <span className="flex flex-wrap items-center gap-2">
          Autre type :
          <select
            value={docType}
            onChange={(e) => onType(e.target.value)}
            className="rounded-md border border-slate-200 px-2 py-0.5 text-sm text-slate-800"
            aria-label="Changer de type de document"
          >
            {types.map((t) => (
              <option key={t.doc_type} value={t.doc_type}>
                {typeLabel(t.doc_type, t.label)}
              </option>
            ))}
          </select>
        </span>
      }
    >
      {!data || !k ? (
        <Loading error={error} />
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <Figure
              label="Documents analysés"
              value={k.documents.valeur}
              hint={`${k.documents.valeurs} champs évalués`}
            />
            <Figure
              label="Précision moyenne"
              value={pct(k.precision.valeur)}
              hint={k.precision.evolution === null ? "Évolution n/d" : undefined}
            />
            <Figure label="Taux d'erreur" value={pct(k.taux_erreur.valeur)} />
            <Figure label="Documents corrects" value={pct(k.taux_corrects.valeur)} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Section title="Champs les plus problématiques">
              {data.champs.length === 0 ? (
                <p className="text-sm text-slate-500">Aucun champ évalué.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {[...data.champs]
                    .sort((a, b) => b.erreurs - a.erreurs || (a.precision ?? 101) - (b.precision ?? 101))
                    .slice(0, 6)
                    .map((f) => (
                      <li key={f.champ}>
                        <button
                          type="button"
                          onClick={() => onField(f.champ)}
                          className="flex w-full items-center gap-3 py-2 text-left text-sm hover:text-blue-700"
                        >
                          <span className="min-w-0 flex-1 truncate">{humanize(f.champ)}</span>
                          <span className="text-xs tabular-nums text-slate-500">
                            {f.erreurs}/{f.valeurs}
                          </span>
                          <span className="w-14 text-right tabular-nums">{pct(f.precision)}</span>
                          <StatusBadge status={f.statut} />
                        </button>
                      </li>
                    ))}
                </ul>
              )}
            </Section>

            <Section title="Répartition des erreurs par champ">
              {errorsByField.length === 0 ? (
                <p className="text-sm text-slate-500">Aucune erreur sur la période : aucun champ corrigé.</p>
              ) : (
                <ResponsiveContainer width="100%" height={Math.max(120, errorsByField.length * 30)}>
                  <BarChart data={errorsByField} layout="vertical" margin={{ left: 8, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="champ" width={120} tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => [String(v), "Erreurs"]} />
                    <Bar
                      dataKey="erreurs"
                      fill="#f97316"
                      radius={[0, 4, 4, 0]}
                      maxBarSize={18}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </Section>
          </div>

          <Section title="Évolution de la qualité">
            {data.evolution.points.length === 0 ? (
              <p className="text-sm text-slate-500">Aucun document validé sur la période.</p>
            ) : (
              <TrendChart points={data.evolution.points} granularity={data.evolution.granularite} height={220} />
            )}
          </Section>
        </div>
      )}
    </ReportModal>
  );
}

/** Vue détaillée d'un champ : valeurs justes / corrigées, nature des erreurs, évolution, types concernés. */
export function FieldDetailView({
  field,
  params,
  onClose,
}: {
  field: string;
  params: ReportParams;
  onClose: () => void;
}) {
  const { data, error } = useFetch<FieldDetail>("/insights/evaluation/field", { ...params, name: field });
  const totalErrors = data?.incorrectes ?? 0;

  return (
    <ReportModal
      onClose={onClose}
      title={`Champ · ${humanize(field)}`}
      subtitle="Comparaison des valeurs extraites aux valeurs validées par les opérateurs, sur la période choisie."
    >
      {!data ? (
        <Loading error={error} />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <StatusBadge status={data.statut} />
            <span>Évolution vs période précédente :</span>
            <Evolution value={data.evolution} />
            {data.precision_precedente !== null && (
              <span className="text-xs text-slate-400">(précédente : {pct(data.precision_precedente)})</span>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-4">
            <Figure label="Documents concernés" value={data.documents} />
            <Figure label="Valeurs correctes" value={data.correctes} hint={`sur ${data.valeurs} évaluée(s)`} />
            <Figure label="Valeurs incorrectes" value={data.incorrectes} hint="corrigées par un opérateur" />
            <Figure label="Taux de précision" value={pct(data.precision)} />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Section title="Répartition des erreurs">
              {totalErrors === 0 ? (
                <p className="text-sm text-slate-500">
                  Aucune erreur : toutes les valeurs ont été validées telles quelles.
                </p>
              ) : (
                <ul className="space-y-3">
                  {data.repartition_erreurs.map((r) => (
                    <li key={r.cle} className="text-sm">
                      <div className="mb-1 flex justify-between gap-2">
                        <span className="text-slate-700">{r.label}</span>
                        <span className="tabular-nums text-slate-500">{r.nombre}</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div className="h-full bg-orange-500" style={{ width: `${(100 * r.nombre) / totalErrors}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            <Section title="Types de documents concernés">
              <ul className="space-y-2">
                {data.types.map((t) => {
                  const [Icon, tone] = typeIcon(t.doc_type);
                  return (
                    <li key={t.doc_type} className="grid grid-cols-[auto_1fr_5rem_3.5rem] items-center gap-3 text-sm">
                      <span className={`rounded-md p-1 ${tone}`}>
                        <Icon size={14} />
                      </span>
                      <span className="min-w-0 truncate">
                        {typeLabel(t.doc_type, t.label)}
                        <span className="text-xs text-slate-400">
                          {" "}
                          · {t.erreurs}/{t.valeurs} erreur(s)
                        </span>
                      </span>
                      <span className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                        <span
                          className={`block h-full ${precisionTone(t.precision)}`}
                          style={{ width: `${t.precision ?? 0}%` }}
                        />
                      </span>
                      <span className="text-right tabular-nums">{pct(t.precision)}</span>
                    </li>
                  );
                })}
              </ul>
            </Section>
          </div>

          <Section title="Évolution dans le temps">
            {data.serie.length === 0 ? (
              <p className="text-sm text-slate-500">Aucune valeur sur la période.</p>
            ) : (
              <TrendChart points={data.serie} granularity={data.granularite} height={200} />
            )}
          </Section>
        </div>
      )}
    </ReportModal>
  );
}
