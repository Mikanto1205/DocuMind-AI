import { useId } from "react";
import { SlidersHorizontal } from "lucide-react";
import { typeLabel } from "@/shared/utils";
import type { FtCriteria, FtOverview } from "@/features/quality/types";

/** Critères d'export. Ils sont appliqués par le serveur (aperçu et génération) ; ici, seulement saisis. */
export function CriteriaForm({
  overview,
  value,
  onChange,
}: {
  overview: FtOverview;
  value: FtCriteria;
  onChange: (c: FtCriteria) => void;
}) {
  const id = useId();
  const set = (patch: Partial<FtCriteria>) => onChange({ ...value, ...patch });
  const badPeriod = !!value.date_from && !!value.date_to && value.date_from > value.date_to;
  const toggles: [keyof FtCriteria, string, string][] = [
    ["human_only", "Validés par un humain uniquement", "Exclut les documents validés automatiquement."],
    ["corrected_only", "Documents corrigés uniquement", "Au moins un champ modifié par un utilisateur."],
    ["exclude_invalid", "Exclure les exemples incomplets ou invalides", "Recommandé : sinon, confirmation requise."],
    ["anonymize", "Anonymiser les données personnelles", "Noms, e-mails, téléphones remplacés par des jetons."],
    ["exclude_bank", "Exclure IBAN et coordonnées bancaires", "Champs bancaires retirés, IBAN masqués dans le texte."],
  ];

  return (
    <section className="card h-fit space-y-4 p-5" aria-labelledby={`${id}-t`}>
      <h3 id={`${id}-t`} className="flex items-center gap-2 font-semibold text-slate-900">
        <SlidersHorizontal size={18} className="text-blue-600" aria-hidden />
        Configuration de l'export
      </h3>

      <fieldset>
        <legend className="text-sm font-medium text-slate-700">Période de validation des corrections</legend>
        <div className="mt-1 grid grid-cols-2 gap-2">
          <label className="text-xs text-slate-600">
            Du
            <input
              type="date"
              className="input mt-0.5"
              value={value.date_from ?? ""}
              max={value.date_to ?? undefined}
              onChange={(e) => set({ date_from: e.target.value || null })}
              aria-invalid={badPeriod}
            />
          </label>
          <label className="text-xs text-slate-600">
            Au
            <input
              type="date"
              className="input mt-0.5"
              value={value.date_to ?? ""}
              min={value.date_from ?? undefined}
              onChange={(e) => set({ date_to: e.target.value || null })}
              aria-invalid={badPeriod}
            />
          </label>
        </div>
        {badPeriod && (
          <p role="alert" className="mt-1 text-xs text-red-700">
            La date de début doit précéder la date de fin.
          </p>
        )}
      </fieldset>

      <fieldset>
        <legend className="text-sm font-medium text-slate-700">Types de document</legend>
        <p className="text-xs text-slate-600">Aucun coché : tous les types.</p>
        <div className="mt-1 max-h-40 space-y-1 overflow-y-auto">
          {overview.doc_types.map((t) => (
            <label key={t.id} className="flex items-center gap-2 text-sm text-slate-800">
              <input
                type="checkbox"
                checked={value.doc_types.includes(t.id)}
                onChange={(e) =>
                  set({
                    doc_types: e.target.checked
                      ? [...value.doc_types, t.id]
                      : value.doc_types.filter((x) => x !== t.id),
                  })
                }
              />
              <span className="flex-1">{typeLabel(t.id, t.label)}</span>
              <span className="text-xs tabular-nums text-slate-600">
                {t.count} validé{t.count > 1 ? "s" : ""}
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">Qualité et confidentialité</legend>
        {toggles.map(([k, label, help]) => (
          <label key={k} className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-1"
              checked={value[k] as boolean}
              onChange={(e) => set({ [k]: e.target.checked })}
            />
            <span>
              <span className="text-slate-800">{label}</span>
              <span className="block text-xs text-slate-600">{help}</span>
            </span>
          </label>
        ))}
        {value.anonymize && (
          <p className="rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600">
            {overview.ner_enabled
              ? "Les noms de personnes cités dans le texte sont aussi détectés et masqués."
              : "Les noms cités dans le texte libre ne sont masqués que s'ils figurent dans un champ (nom, client, titulaire…). Détection automatique des noms : désactivée (GROQ_MASK_NAMES)."}
          </p>
        )}
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">Format et plateforme visée</legend>
        <label className="block text-xs text-slate-600">
          Format du fichier
          <select
            className="input mt-0.5"
            value={value.format}
            onChange={(e) => set({ format: e.target.value as FtCriteria["format"] })}
          >
            <optgroup label="Amélioration d'un LLM">
              {overview.formats
                .filter((f) => f.usage === "llm")
                .map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label}
                  </option>
                ))}
            </optgroup>
            <optgroup label="Modèle d'extraction spécialisé">
              {overview.formats
                .filter((f) => f.usage === "extraction")
                .map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label}
                  </option>
                ))}
            </optgroup>
          </select>
        </label>
        <label className="block text-xs text-slate-600">
          Plateforme de fine-tuning
          <select
            className="input mt-0.5"
            value={value.target}
            onChange={(e) => set({ target: e.target.value as FtCriteria["target"] })}
          >
            {overview.targets.map((t) => {
              const c = overview.compatibility[`${value.format}:${t.id}`];
              return (
                <option key={t.id} value={t.id}>
                  {t.label}
                  {c?.level === "incompatible" ? " — incompatible" : c?.level === "a_verifier" ? " — à vérifier" : ""}
                </option>
              );
            })}
          </select>
        </label>
      </fieldset>
      <button
        type="button"
        className="text-sm text-blue-700 hover:underline"
        onClick={() => onChange(overview.defaults)}
      >
        Rétablir les critères recommandés
      </button>
    </section>
  );
}
