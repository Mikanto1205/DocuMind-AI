import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ExternalLink, Eye, FileText, Info, Loader2 } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useToast } from "@/shared/components/toast/useToast";
import type { Category, Operator, RuleSuggestion, Severity, SuggestionPreview } from "@/features/rules/types";
import { fmtDateTime, OPERATORS, SEVERITIES, VALUE_OPERATORS } from "@/features/rules/labels";

const CATEGORY_BY_SOURCE: Record<string, Category> = { montant: "finance", format: "format" };
type Draft = Pick<RuleSuggestion, "name" | "description" | "operator" | "value" | "severity">;

/** Examen d'une suggestion : justification, proposition modifiable, aperçu des conséquences, décision.
 * Lecture seule pour le superviseur ; seul l'administrateur décide. Rien n'est appliqué sans « Accepter ». */
export function SuggestionDialog({
  suggestion: s,
  canDecide,
  typeName,
  onClose,
  onDecided,
}: {
  suggestion: RuleSuggestion;
  canDecide: boolean;
  typeName: (t: string) => string;
  onClose: () => void;
  onDecided: () => void;
}) {
  const toast = useToast();
  const pending = s.status === "en_attente";
  const editable = canDecide && pending;
  const [draft, setDraft] = useState<Draft>({
    name: s.name,
    description: s.description,
    operator: s.operator,
    value: s.value,
    severity: s.severity,
  });
  const [decision, setDecision] = useState<"ponctuelle" | "permanente">("permanente");
  const [activate, setActivate] = useState(false);
  const [refusing, setRefusing] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<SuggestionPreview | null>(null);
  const [previewError, setPreviewError] = useState("");
  const needsValue = VALUE_OPERATORS.includes(draft.operator);
  const missingValue = needsValue && !(draft.value ?? "").trim();

  const body = () => ({
    name: draft.name.trim(),
    description: draft.description?.trim() || null,
    category: CATEGORY_BY_SOURCE[s.source] ?? "validation",
    doc_type: s.doc_type,
    field: s.field,
    operator: draft.operator,
    value: needsValue ? (draft.value ?? "").trim() : null,
    severity: draft.severity,
    active: false,
  });

  // Aperçu des conséquences, recalculé quand la proposition change (lecture seule côté serveur)
  useEffect(() => {
    if (!pending) return;
    if (missingValue) {
      setPreview(null);
      setPreviewError("");
      return;
    }
    const t = setTimeout(() => {
      api
        .post<SuggestionPreview>(`/rules/suggestions/${s.id}/preview`, { rule: body() })
        .then((r) => {
          setPreview(r.data);
          setPreviewError("");
        })
        .catch((e) => setPreviewError(errMsg(e)));
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(draft), pending]);

  const accept = async () => {
    setBusy(true);
    try {
      await api.post(`/rules/suggestions/${s.id}/accept`, {
        decision,
        activate: decision === "permanente" && activate,
        rule: body(),
      });
      toast.success(
        decision === "ponctuelle"
          ? "Suggestion appliquée à ce document."
          : activate
            ? "Règle enregistrée et activée."
            : "Règle enregistrée, inactive : activez-la quand vous le souhaitez.",
        { event: "enregistrement" },
      );
      onDecided();
    } catch (e) {
      toast.error("Impossible d'accepter la suggestion.", { detail: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };
  const refuse = async () => {
    setBusy(true);
    try {
      await api.post(`/rules/suggestions/${s.id}/refuse`, { reason: reason.trim() || null });
      toast.success("Suggestion refusée : elle ne sera plus proposée.", { event: "modification" });
      onDecided();
    } catch (e) {
      toast.error("Impossible de refuser la suggestion.", { detail: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };

  const label = "block text-sm font-medium text-slate-700";
  return (
    <Dialog title={editable ? "Examiner la suggestion" : "Détail de la suggestion"} onClose={onClose} width="max-w-3xl">
      <div className="space-y-4 text-sm">
        {/* Pourquoi cette proposition */}
        <section className="rounded-xl border border-slate-200 bg-slate-50/60 p-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-violet-50 px-2 py-0.5 font-medium text-violet-700">{s.source_label}</span>
            <span className="text-slate-500">
              {typeName(s.doc_type)} · proposée le {fmtDateTime(s.created_at)}
              {s.documents_count > 1 ? ` · ${s.documents_count} documents concernés` : ""}
            </span>
          </div>
          <p className="mt-2 text-slate-700">{s.reason}</p>
          {s.evidence.length > 0 && (
            <dl className="mt-2 flex flex-wrap gap-2">
              {s.evidence.map((e) => (
                <div key={e.label} className="rounded-lg bg-white px-2.5 py-1.5 ring-1 ring-slate-200">
                  <dt className="text-[11px] text-slate-500">{e.label}</dt>
                  <dd className="font-semibold text-slate-900">{e.value}</dd>
                </div>
              ))}
            </dl>
          )}
          {s.document && (
            <Link
              to={`/documents/${s.document.id}`}
              className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
            >
              <FileText size={13} aria-hidden />
              Document d'origine : {s.document.filename}
              <ExternalLink size={12} aria-hidden />
            </Link>
          )}
        </section>

        {/* Règle proposée (modifiable avant acceptation) */}
        <section className="space-y-3">
          <h3 className="font-semibold text-slate-900">Règle proposée</h3>
          <label className={label}>
            Nom
            <input
              className="input mt-1"
              value={draft.name}
              disabled={!editable}
              maxLength={150}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            <div className={label}>
              Champ contrôlé
              <p className="input mt-1 bg-slate-50 text-slate-600">{s.field.replace(/_/g, " ")}</p>
            </div>
            <label className={label}>
              Condition
              <select
                className="input mt-1"
                value={draft.operator}
                disabled={!editable}
                onChange={(e) => setDraft({ ...draft, operator: e.target.value as Operator })}
              >
                {(Object.keys(OPERATORS) as Operator[]).map((o) => (
                  <option key={o} value={o}>
                    {OPERATORS[o]}
                  </option>
                ))}
              </select>
            </label>
            <label className={label}>
              {s.needs_value ? "Seuil défini par votre organisation" : "Valeur attendue"}
              <input
                className="input mt-1"
                value={draft.value ?? ""}
                disabled={!editable || !needsValue}
                placeholder={needsValue ? (s.needs_value ? "À définir" : "") : "Sans objet"}
                onChange={(e) => setDraft({ ...draft, value: e.target.value })}
                aria-invalid={editable && missingValue}
              />
            </label>
          </div>
          <label className={label}>
            Gravité de l'anomalie signalée
            <select
              className="input mt-1"
              value={draft.severity}
              disabled={!editable}
              onChange={(e) => setDraft({ ...draft, severity: e.target.value as Severity })}
            >
              {(Object.keys(SEVERITIES) as Severity[]).map((k) => (
                <option key={k} value={k}>
                  {SEVERITIES[k].label} — {SEVERITIES[k].help}
                </option>
              ))}
            </select>
          </label>
          {s.needs_value && (
            <p className="flex gap-1.5 text-xs text-slate-500">
              <Info size={14} className="mt-px shrink-0" aria-hidden />
              Aucun seuil n'est proposé automatiquement : saisissez celui fixé par votre organisation.
            </p>
          )}
        </section>

        {/* Aperçu des conséquences */}
        {pending && (
          <section className="rounded-xl border border-blue-100 bg-blue-50/50 p-3">
            <h3 className="flex items-center gap-2 font-semibold text-slate-900">
              <Eye size={16} className="text-blue-600" aria-hidden />
              Aperçu des conséquences
            </h3>
            {missingValue ? (
              <p className="mt-1 text-slate-600">Définissez la valeur pour voir les conséquences.</p>
            ) : previewError ? (
              <p className="mt-1 text-red-700">{previewError}</p>
            ) : !preview ? (
              <p className="mt-1 flex items-center gap-2 text-slate-500">
                <Loader2 size={14} className="animate-spin" aria-hidden />
                Calcul de l'aperçu…
              </p>
            ) : (
              <ul className="mt-1 space-y-1 text-slate-700">
                {preview.consequences.map((c) => (
                  <li key={c} className="flex gap-1.5">
                    {preview.anomaly ? (
                      <AlertTriangle size={14} className="mt-0.5 shrink-0 text-amber-600" aria-hidden />
                    ) : (
                      <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-emerald-600" aria-hidden />
                    )}
                    {c}
                  </li>
                ))}
                {preview.scope && (
                  <li className="flex gap-1.5">
                    <Info size={14} className="mt-0.5 shrink-0 text-blue-600" aria-hidden />
                    Si la règle devient permanente et active : {preview.scope.flagged} document(s) sur{" "}
                    {preview.scope.checked} actuellement à valider de ce type seraient signalés.
                  </li>
                )}
              </ul>
            )}
          </section>
        )}

        {/* Décision (administrateur) */}
        {editable && !refusing && (
          <section className="space-y-2">
            <h3 className="font-semibold text-slate-900">Comment appliquer cette règle ?</h3>
            <label className="flex cursor-pointer gap-2 rounded-lg border border-slate-200 p-2.5 has-[:checked]:border-violet-400 has-[:checked]:bg-violet-50/50">
              <input
                type="radio"
                name="decision"
                checked={decision === "ponctuelle"}
                onChange={() => setDecision("ponctuelle")}
                disabled={!s.document}
              />
              <span>
                <span className="font-medium text-slate-900">Appliquer uniquement au document d'origine</span>
                <span className="block text-xs text-slate-500">
                  Contrôle exécuté sur ce seul document ; aucune règle permanente n'est enregistrée.
                </span>
              </span>
            </label>
            <label className="flex cursor-pointer gap-2 rounded-lg border border-slate-200 p-2.5 has-[:checked]:border-violet-400 has-[:checked]:bg-violet-50/50">
              <input
                type="radio"
                name="decision"
                checked={decision === "permanente"}
                onChange={() => setDecision("permanente")}
              />
              <span>
                <span className="font-medium text-slate-900">Enregistrer comme règle métier permanente</span>
                <span className="block text-xs text-slate-500">
                  Ajoutée à « Mes règles métier », <b>inactive</b> : elle ne s'applique qu'une fois activée.
                </span>
              </span>
            </label>
            {decision === "permanente" && (
              <label className="ml-6 flex items-center gap-2 text-slate-700">
                <input type="checkbox" checked={activate} onChange={(e) => setActivate(e.target.checked)} />
                Activer dès maintenant (appliquée aux prochains documents de ce type)
              </label>
            )}
          </section>
        )}
        {editable && refusing && (
          <label className={label}>
            Motif du refus (facultatif)
            <textarea
              className="input mt-1"
              rows={2}
              maxLength={500}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
        )}

        {!pending && (
          <p className="rounded-lg bg-slate-50 px-3 py-2 text-slate-700">
            {s.status_label}
            {s.decision === "ponctuelle" ? " — appliquée au document d'origine seulement" : ""}
            {s.decision === "permanente" ? " — enregistrée comme règle" : ""}
            {s.modified ? ", après modification" : ""} · par {s.decided_by ?? "inconnu"}, le {fmtDateTime(s.decided_at)}
            {s.decision_note ? ` · motif : ${s.decision_note}` : ""}
          </p>
        )}
        {pending && !canDecide && (
          <p className="text-xs text-slate-500">Consultation seule : seul un administrateur peut décider.</p>
        )}

        {editable && (
          <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
            {refusing ? (
              <>
                <button type="button" className="btn-secondary" onClick={() => setRefusing(false)} disabled={busy}>
                  Retour
                </button>
                <button
                  type="button"
                  className="btn-primary !bg-red-600 hover:!bg-red-700"
                  onClick={refuse}
                  disabled={busy}
                >
                  Confirmer le refus
                </button>
              </>
            ) : (
              <>
                <button type="button" className="btn-secondary" onClick={() => setRefusing(true)} disabled={busy}>
                  Refuser
                </button>
                <button
                  type="button"
                  className="btn-primary !bg-violet-600 hover:!bg-violet-700"
                  onClick={accept}
                  disabled={busy || missingValue || draft.name.trim().length < 3}
                >
                  Accepter
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </Dialog>
  );
}
