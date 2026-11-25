import type { ReactNode } from "react";
import { AlertTriangle, ArrowDown, ArrowUp, Lightbulb } from "lucide-react";
import { humanize, typeLabel } from "@/shared/utils";
import type { Comparison, FieldDiff } from "@/features/quality/types";
import { COMPARISON, pct, pts } from "@/features/quality/components/evaluation/format";

function Section({ title, children, count }: { title: string; children: ReactNode; count?: number }) {
  return (
    <section className="rounded-xl border border-slate-200 p-4">
      <h4 className="mb-2 text-sm font-semibold text-slate-800">
        {title}
        {count !== undefined && <span className="ml-1.5 text-xs font-normal text-slate-400">({count})</span>}
      </h4>
      {children}
    </section>
  );
}

function DiffList({ rows, empty }: { rows: FieldDiff[]; empty: string }) {
  if (!rows.length) return <p className="text-sm text-slate-500">{empty}</p>;
  return (
    <ul className="max-h-56 space-y-1 overflow-y-auto text-xs">
      {rows.map((r, i) => (
        <li key={i} className="rounded-md bg-slate-50 px-2 py-1.5" dir="auto">
          <b>{r.case}</b> · {humanize(r.field)} : attendu « {r.expected} » — avant « {r.before ?? "—"} », après «{" "}
          {r.after ?? "—"} »
        </li>
      ))}
    </ul>
  );
}

const Evo = ({ before, after }: { before: number | null; after: number | null }) => {
  const d = before !== null && after !== null ? Math.round((after - before) * 10) / 10 : null;
  return (
    <span
      className={`tabular-nums ${d === null || d === 0 ? "text-slate-500" : d > 0 ? "text-emerald-600" : "text-red-600"}`}
    >
      {d === null ? "—" : pts(d)}
    </span>
  );
};

/** Analyse complète d'une comparaison : chiffres, champs améliorés et régressés, classification, erreurs,
 * résultats par type et par champ, recommandations tirées des résultats. */
export function ComparisonDetail({
  c,
  labels = ["Actuelle", "Candidate"],
}: {
  c: Comparison;
  labels?: [string, string];
}) {
  const meta = COMPARISON[c.status];
  if (c.status === "insuffisant")
    return <p className={`rounded-xl border p-4 text-sm text-amber-900 ${meta.tone}`}>{c.message}</p>;

  return (
    <div className="space-y-4">
      <div className={`rounded-xl border p-4 ${meta.tone}`}>
        <p className="font-semibold text-slate-900">{meta.title}</p>
        <p className="text-sm text-slate-700">{c.message}</p>
        <p className="mt-1 text-xs text-slate-500">
          Comparé sur {c.common_fields} champ(s) de {c.common_cases} document(s) communs aux deux évaluations.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-4">
        {[
          [`Précision · ${labels[0]}`, pct(c.precision_before)],
          [`Précision · ${labels[1]}`, pct(c.precision_after)],
          [`Classification · ${labels[0]}`, pct(c.classification_before)],
          [`Classification · ${labels[1]}`, pct(c.classification_after)],
        ].map(([l, v]) => (
          <div key={l} className="rounded-xl border border-slate-200 p-3">
            <p className="text-xs text-slate-500">{l}</p>
            <p className="mt-1 text-xl font-bold tabular-nums text-slate-900">{v}</p>
          </div>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Champs améliorés" count={c.improved_count}>
          <DiffList rows={c.improved ?? []} empty="Aucun champ amélioré." />
        </Section>
        <Section title="Champs ayant régressé" count={c.regressed_count}>
          <DiffList rows={c.regressed ?? []} empty="Aucune régression." />
        </Section>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Résultats par type de document">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500">
              <tr>
                <th className="py-1">Type</th>
                <th>Champs</th>
                <th>{labels[0]}</th>
                <th>{labels[1]}</th>
                <th>Écart</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(c.by_type ?? []).map((t) => (
                <tr key={t.doc_type}>
                  <td className="py-1.5">{typeLabel(t.doc_type)}</td>
                  <td className="tabular-nums">{t.total}</td>
                  <td className="tabular-nums">{pct(t.before)}</td>
                  <td className="tabular-nums">{pct(t.after)}</td>
                  <td>
                    <Evo before={t.before} after={t.after} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
        <Section title="Analyse par champ">
          <ul className="max-h-56 space-y-1 overflow-y-auto text-sm">
            {(c.by_field ?? []).map((f) => (
              <li key={f.field} className="flex items-center justify-between gap-2">
                <span className="truncate">{humanize(f.field)}</span>
                <span className="flex shrink-0 items-center gap-3 text-xs tabular-nums text-slate-500">
                  {pct(f.before)} → {pct(f.after)}
                  <Evo before={f.before} after={f.after} />
                </span>
              </li>
            ))}
          </ul>
        </Section>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Différences de classification" count={c.classification_changes?.length}>
          {c.classification_changes?.length ? (
            <ul className="space-y-1 text-xs">
              {c.classification_changes.map((x, i) => (
                <li key={i}>
                  <b>{x.case}</b> (attendu {typeLabel(x.expected)}) : {x.before ? typeLabel(x.before) : "—"} →{" "}
                  {x.after ? typeLabel(x.after) : "—"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">Même type détecté pour tous les documents.</p>
          )}
        </Section>
        <Section title="Documents en échec (configuration candidate)" count={c.failures?.length}>
          {c.failures?.length ? (
            <ul className="space-y-1 text-xs text-red-700">
              {c.failures.map((x, i) => (
                <li key={i} className="flex gap-1.5">
                  <AlertTriangle size={12} className="mt-0.5 shrink-0" />
                  <span>
                    <b>{x.case}</b> : {x.error}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-500">Aucun document en échec.</p>
          )}
        </Section>
      </div>

      {!!c.recommendations?.length && (
        <Section title="Recommandations">
          <ul className="space-y-1.5 text-sm text-slate-700">
            {c.recommendations.map((r, i) => (
              <li key={i} className="flex gap-2">
                <Lightbulb size={15} className="mt-0.5 shrink-0 text-amber-500" />
                {r}
              </li>
            ))}
          </ul>
        </Section>
      )}
      <p className="flex items-center gap-3 text-[11px] text-slate-400">
        <span className="flex items-center gap-1">
          <ArrowUp size={11} className="text-emerald-600" /> amélioration
        </span>
        <span className="flex items-center gap-1">
          <ArrowDown size={11} className="text-red-600" /> régression
        </span>
        Champs comparés seulement s'ils existent dans les deux évaluations.
      </p>
    </div>
  );
}
