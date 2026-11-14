import { useMemo, useState, type FormEvent } from "react";
import { AlertTriangle, Info, RotateCcw } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { humanize } from "@/shared/utils";
import { CATEGORIES, NUMERIC_OPERATORS, OPERATORS, SEVERITIES, VALUE_OPERATORS } from "@/features/rules/labels";
import type { Category, FieldCatalog, FieldKind, Operator, Rule, RuleInput, Severity } from "@/features/rules/types";

const EMPTY: RuleInput = {
  name: "",
  description: null,
  category: "validation",
  doc_type: "facture",
  field: "",
  operator: "required",
  value: null,
  severity: "moyenne",
  active: true,
};

const KIND_LABEL: Record<FieldKind, string> = { number: "Nombre", date: "Date", text: "Texte" };

const fromRule = (r: Rule): RuleInput => ({
  name: r.name,
  description: r.description,
  category: r.category ?? "validation",
  doc_type: r.doc_type,
  field: r.field,
  operator: r.operator,
  value: r.value,
  severity: r.severity,
  active: r.active,
});

/** Création ou modification d'une règle. Les opérateurs proposés dépendent de la nature du champ (catalogue
 * fourni par le serveur) ; le serveur revalide tout et renvoie un message clair en cas d'erreur. */
export function RuleForm({
  rule,
  docTypes,
  onSaved,
  onClose,
}: {
  rule: Rule | null;
  docTypes: [string, string][];
  onSaved: (r: Rule, created: boolean) => void;
  onClose: () => void;
}) {
  const initial = useMemo(() => (rule ? fromRule(rule) : EMPTY), [rule]);
  const [form, setForm] = useState<RuleInput>(initial);
  const [kindOverride, setKindOverride] = useState<FieldKind | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState("");
  const [busy, setBusy] = useState(false);
  const catalog = useFetch<FieldCatalog>("/rules/fields");

  const set = <K extends keyof RuleInput>(k: K, v: RuleInput[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    setErrors((e) => ({ ...e, [k]: "" }));
  };

  // Champs proposés pour le type choisi ; nature connue du serveur, sinon choisie par l'utilisateur
  const fields = useMemo(
    () => (catalog.data?.fields ?? []).filter((f) => form.doc_type === "*" || f.doc_types.includes(form.doc_type)),
    [catalog.data, form.doc_type],
  );
  const known = catalog.data?.fields.find((f) => f.name === form.field.trim());
  const kind: FieldKind = known?.kind ?? kindOverride ?? (rule?.field === form.field ? rule.field_kind : "text");
  const operators = catalog.data?.operators[kind] ?? [];
  const operator: Operator = operators.includes(form.operator) ? form.operator : (operators[0] ?? form.operator);
  const needsValue = VALUE_OPERATORS.includes(operator);
  const numeric = NUMERIC_OPERATORS.includes(operator) || (kind === "number" && ["eq", "neq"].includes(operator));

  const typeName =
    form.doc_type === "*"
      ? "tout document"
      : `chaque ${(docTypes.find(([k]) => k === form.doc_type)?.[1] ?? form.doc_type).toLowerCase()}`;
  const sentence = form.field.trim()
    ? `Pour ${typeName}, le champ « ${humanize(form.field.trim())} » ${
        operator === "required"
          ? "doit être renseigné"
          : operator === "empty"
            ? "doit être vide"
            : `doit ${operator === "contains" ? "contenir" : operator === "regex" ? "correspondre au motif" : `être ${OPERATORS[operator].toLowerCase()}`} ${form.value ? `« ${form.value} »` : "…"}`
      }. Sinon : anomalie de gravité ${SEVERITIES[form.severity].label.toLowerCase()}.`
    : null;

  const validate = () => {
    const e: Record<string, string> = {};
    if (form.name.trim().length < 3) e.name = "Nom requis (3 caractères au moins).";
    if (!/^[a-z0-9_]{1,60}$/.test(form.field.trim())) e.field = "Champ requis : lettres minuscules, chiffres et « _ ».";
    if (needsValue && !(form.value ?? "").trim()) e.value = "Valeur attendue requise pour cet opérateur.";
    else if (numeric && needsValue && Number.isNaN(Number((form.value ?? "").replace(/\s/g, "").replace(",", "."))))
      e.value = "Cet opérateur compare des nombres : saisissez un nombre.";
    setErrors(e);
    return Object.keys(e).length === 0;
  };

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    setServerError("");
    if (!validate()) return;
    const body: RuleInput = {
      ...form,
      name: form.name.trim(),
      field: form.field.trim(),
      operator,
      value: needsValue ? (form.value ?? "").trim() : null,
      description: (form.description ?? "").trim() || null,
    };
    setBusy(true);
    try {
      const r = rule ? await api.put<Rule>(`/rules/${rule.id}`, body) : await api.post<Rule>("/rules", body);
      onSaved(r.data, !rule);
    } catch (e) {
      setServerError(errMsg(e));
    } finally {
      setBusy(false);
    }
  };

  const err = (k: string) => errors[k] && <p className="mt-1 text-xs text-red-600">{errors[k]}</p>;

  return (
    <Dialog title={rule ? "Modifier la règle" : "Nouvelle règle"} onClose={onClose} width="max-w-2xl">
      <form onSubmit={submit} className="space-y-5" noValidate>
        <fieldset className="space-y-3">
          <legend className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Informations générales
          </legend>
          <div>
            <label className="text-sm font-medium text-slate-700" htmlFor="rule-name">
              Nom de la règle <span className="text-red-500">*</span>
            </label>
            <input
              id="rule-name"
              className="input mt-1"
              maxLength={150}
              autoFocus
              placeholder="Ex. Vérification du montant TTC"
              value={form.name}
              onChange={(e) => set("name", e.target.value)}
            />
            {err("name")}
          </div>
          <div>
            <label className="text-sm font-medium text-slate-700" htmlFor="rule-desc">
              Description
            </label>
            <textarea
              id="rule-desc"
              className="input mt-1 min-h-[3.5rem] resize-y"
              maxLength={500}
              placeholder="À quoi sert ce contrôle ?"
              value={form.description ?? ""}
              onChange={(e) => set("description", e.target.value)}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-sm font-medium text-slate-700" htmlFor="rule-type">
                Type de document
              </label>
              <select
                id="rule-type"
                className="input mt-1"
                value={form.doc_type}
                onChange={(e) => set("doc_type", e.target.value)}
              >
                <option value="*">Tous les types</option>
                {docTypes.map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700" htmlFor="rule-cat">
                Catégorie
              </label>
              <select
                id="rule-cat"
                className="input mt-1"
                value={form.category}
                onChange={(e) => set("category", e.target.value as Category)}
              >
                {Object.entries(CATEGORIES).map(([k, c]) => (
                  <option key={k} value={k}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </fieldset>

        <fieldset className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/60 p-4">
          <legend className="px-1 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Condition métier
          </legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-sm font-medium text-slate-700" htmlFor="rule-field">
                Champ à contrôler <span className="text-red-500">*</span>
              </label>
              <input
                id="rule-field"
                className="input mt-1"
                list="rule-fields"
                placeholder="Ex. montant_ttc"
                value={form.field}
                onChange={(e) => set("field", e.target.value.toLowerCase())}
              />
              <datalist id="rule-fields">
                {fields.map((f) => (
                  <option key={f.name} value={f.name}>
                    {humanize(f.name)} · {KIND_LABEL[f.kind]}
                  </option>
                ))}
              </datalist>
              {err("field")}
              {form.field.trim() && !known && (
                <label className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
                  Champ jamais extrait jusqu'ici · nature :
                  <select
                    value={kind}
                    onChange={(e) => setKindOverride(e.target.value as FieldKind)}
                    className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-xs"
                  >
                    {Object.entries(KIND_LABEL).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {known && (
                <p className="mt-1 text-xs text-slate-400">
                  {humanize(known.name)} · {KIND_LABEL[known.kind]}
                </p>
              )}
            </div>
            <div>
              <label className="text-sm font-medium text-slate-700" htmlFor="rule-op">
                Opérateur
              </label>
              <select
                id="rule-op"
                className="input mt-1"
                value={operator}
                onChange={(e) => set("operator", e.target.value as Operator)}
                disabled={!operators.length}
              >
                {operators.map((o) => (
                  <option key={o} value={o}>
                    {OPERATORS[o]}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-slate-400">
                Opérateurs adaptés à un champ de type {KIND_LABEL[kind].toLowerCase()}.
              </p>
            </div>
          </div>
          {needsValue && (
            <div>
              <label className="text-sm font-medium text-slate-700" htmlFor="rule-value">
                {operator === "regex" ? "Motif attendu" : "Valeur attendue"} <span className="text-red-500">*</span>
              </label>
              <input
                id="rule-value"
                className="input mt-1 font-mono"
                inputMode={numeric ? "decimal" : undefined}
                placeholder={numeric ? "Ex. 50000000" : operator === "regex" ? "Ex. FA-[0-9]{4}" : "Ex. ABC SARL"}
                value={form.value ?? ""}
                onChange={(e) => set("value", e.target.value)}
              />
              {err("value")}
            </div>
          )}
          <div>
            <p className="text-sm font-medium text-slate-700">Gravité en cas de non-respect</p>
            <div className="mt-1 grid grid-cols-3 gap-2" role="radiogroup" aria-label="Gravité">
              {(Object.entries(SEVERITIES) as [Severity, (typeof SEVERITIES)[Severity]][]).map(([k, s]) => (
                <button
                  key={k}
                  type="button"
                  role="radio"
                  aria-checked={form.severity === k}
                  onClick={() => set("severity", k)}
                  title={s.help}
                  className={`rounded-lg border px-3 py-2 text-left text-sm transition ${
                    form.severity === k
                      ? "border-violet-400 bg-violet-50 ring-2 ring-violet-100"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <span className="block font-medium text-slate-800">{s.label}</span>
                  <span className="block text-[11px] leading-tight text-slate-500">{s.help}</span>
                </button>
              ))}
            </div>
          </div>
          {sentence && (
            <p className="flex items-start gap-2 rounded-lg bg-white px-3 py-2 text-sm text-slate-700 ring-1 ring-violet-100">
              <Info size={15} className="mt-0.5 shrink-0 text-violet-600" />
              {sentence}
            </p>
          )}
        </fieldset>

        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={form.active}
            onChange={(e) => set("active", e.target.checked)}
            className="h-4 w-4 accent-violet-600"
          />
          Règle active (appliquée aux prochains documents traités)
        </label>

        {serverError && (
          <p className="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertTriangle size={15} className="mt-0.5 shrink-0" />
            {serverError}
          </p>
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4">
          <button
            type="button"
            className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-800"
            onClick={() => {
              setForm(initial);
              setErrors({});
              setServerError("");
              setKindOverride(null);
            }}
          >
            <RotateCcw size={14} />
            Réinitialiser
          </button>
          <div className="flex gap-2">
            <button type="button" className="btn-secondary" onClick={onClose}>
              Annuler
            </button>
            <button className="btn-primary !bg-violet-600 hover:!bg-violet-700" disabled={busy}>
              {busy ? "Enregistrement…" : "Enregistrer la règle"}
            </button>
          </div>
        </div>
      </form>
    </Dialog>
  );
}
