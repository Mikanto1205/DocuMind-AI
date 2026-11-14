import { AlertTriangle, CircleAlert, FlaskConical, Pencil } from "lucide-react";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { humanize, typeLabel } from "@/shared/utils";
import { categoryLabel, fmtDateTime, OPERATORS, SEVERITIES, STATUSES } from "@/features/rules/labels";
import type { Rule, RuleDetail as Detail } from "@/features/rules/types";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-slate-800">{children}</dd>
    </>
  );
}

/** Détail d'une règle : configuration, diagnostic, résultats d'application conservés et historique. */
export function RuleDetail({
  rule,
  canEdit,
  onEdit,
  onTest,
  onClose,
}: {
  rule: Rule;
  canEdit: boolean;
  onEdit: () => void;
  onTest: () => void;
  onClose: () => void;
}) {
  const { data, error } = useFetch<Detail>(`/rules/${rule.id}`);
  const r = data ?? rule;
  const st = STATUSES[r.status];

  return (
    <Dialog title={r.name} onClose={onClose} width="max-w-2xl">
      <div className="space-y-4">
        {r.description && <p className="text-sm text-slate-600">{r.description}</p>}
        <p className="rounded-lg bg-violet-50 px-3 py-2 text-sm text-violet-900">{r.condition}</p>

        {r.problems.length > 0 && (
          <ul className="space-y-1.5">
            {r.problems.map((p, i) => (
              <li
                key={i}
                className={`flex items-start gap-2 rounded-lg px-3 py-2 text-sm ${
                  p.niveau === "erreur" ? "bg-red-50 text-red-700" : "bg-amber-50 text-amber-800"
                }`}
              >
                {p.niveau === "erreur" ? (
                  <CircleAlert size={15} className="mt-0.5 shrink-0" />
                ) : (
                  <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                )}
                {p.message}
              </li>
            ))}
          </ul>
        )}

        <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
          <Row label="Catégorie">{categoryLabel(r.category)}</Row>
          <Row label="Type de document">{r.doc_type === "*" ? "Tous les types" : typeLabel(r.doc_type)}</Row>
          <Row label="Champ contrôlé">
            {humanize(r.field)} <code className="ml-1 text-xs text-slate-400">{r.field}</code>
          </Row>
          <Row label="Condition">{OPERATORS[r.operator]}</Row>
          <Row label="Valeur attendue">{r.value ? <code className="text-xs">{r.value}</code> : "Sans objet"}</Row>
          <Row label="Gravité">
            <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${SEVERITIES[r.severity].tone}`}>
              {SEVERITIES[r.severity].label}
            </span>{" "}
            <span className="text-xs text-slate-400">{SEVERITIES[r.severity].help}</span>
          </Row>
          <Row label="Statut">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ${st.tone}`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${st.dot}`} />
              {st.label}
            </span>
          </Row>
          <Row label="Création">
            {r.created_at ? fmtDateTime(r.created_at) : "Inconnue (règle antérieure au suivi)"}
          </Row>
          <Row label="Dernière modification">
            {fmtDateTime(r.updated_at)}
            {r.updated_by && ` par ${r.updated_by}`}
          </Row>
        </dl>

        <section className="rounded-xl border border-slate-200 p-3">
          <h4 className="mb-2 text-sm font-semibold text-slate-800">Résultats d'application</h4>
          {error && <p className="text-sm text-red-600">{error}</p>}
          {!data && !error && <div className="shimmer h-10 rounded-lg" />}
          {data && (
            <>
              <p className="text-sm text-slate-700">
                {data.applications.anomalies === 0
                  ? "Aucune anomalie levée par cette règle pour l'instant."
                  : `${data.applications.anomalies} anomalie(s) levée(s) sur ${data.applications.documents} document(s), dont ${data.applications.ouvertes} encore ouverte(s). Dernière : ${fmtDateTime(data.applications.derniere)}.`}
              </p>
              <p className="mt-1 text-[11px] text-slate-400">
                Comptées d'après le nom de la règle dans les anomalies : une règle renommée ne retrouve pas ses
                anomalies passées.
              </p>
            </>
          )}
        </section>

        {data && data.history.length > 0 && (
          <section>
            <h4 className="mb-2 text-sm font-semibold text-slate-800">Historique</h4>
            <ul className="space-y-1.5 text-sm">
              {data.history.map((h, i) => (
                <li
                  key={i}
                  className="flex flex-wrap justify-between gap-2 border-b border-slate-100 pb-1.5 last:border-0"
                >
                  <span className="text-slate-700">
                    {h.label}
                    {h.changes?.length ? (
                      <span className="text-xs text-slate-400"> ({h.changes.map(humanize).join(", ")})</span>
                    ) : null}
                  </span>
                  <span className="text-xs text-slate-400">
                    {h.user} · {fmtDateTime(h.at)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <div className="flex justify-end gap-2 border-t border-slate-100 pt-4">
          <button type="button" className="btn-secondary" onClick={onTest}>
            <FlaskConical size={15} />
            Tester sur un document
          </button>
          {canEdit && (
            <button type="button" className="btn-primary !bg-violet-600 hover:!bg-violet-700" onClick={onEdit}>
              <Pencil size={15} />
              Modifier
            </button>
          )}
        </div>
      </div>
    </Dialog>
  );
}
