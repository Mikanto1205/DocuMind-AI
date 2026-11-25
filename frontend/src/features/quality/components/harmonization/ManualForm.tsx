import { useId, useState, type FormEvent } from "react";
import { Database, Loader2, Plus, Tag } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { AliasData, AliasRule } from "@/features/quality/types";
import { Step } from "@/features/quality/components/harmonization/parts";

/** Même normalisation que le serveur (aliases.key) : minuscules, sans accents, séparateur « _ ». */
const normalize = (s: string) =>
  s
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");

/** Ajout manuel d'une correspondance : vérifications immédiates, puis contrôle définitif côté serveur. */
export function ManualForm({ data, onAdded }: { data: AliasData; onAdded: (message: string) => Promise<void> }) {
  const [alias, setAlias] = useState("");
  const [canonical, setCanonical] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const aliasId = useId();
  const canonId = useId();
  const hintId = useId();

  const key = normalize(alias);
  const standard = new Set(data.categories.flatMap((c) => c.fields));
  const existing: AliasRule | undefined = data.rules.find((r) => r.alias === key);
  const builtin = data.builtin.items.find((b) => b.alias === key);
  const local =
    alias && key.length < 2
      ? "Saisissez au moins deux lettres ou chiffres."
      : standard.has(key)
        ? `« ${key} » est déjà un champ standard.`
        : existing
          ? `« ${key} » a déjà une règle (${existing.status === "validee" ? "validée" : "désactivée"}) vers « ${existing.canonical} ».`
          : builtin
            ? `« ${key} » est déjà reconnu comme « ${builtin.canonical} » par une correspondance intégrée.`
            : "";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (local || !key || !canonical) return;
    setBusy(true);
    setError("");
    try {
      await api.post("/quality/aliases", { alias: key, canonical });
      setAlias("");
      setCanonical("");
      await onAdded(`Correspondance « ${key} → ${canonical} » ajoutée et validée.`);
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card p-5" aria-labelledby="manual-title">
      <Step n={3} id="manual-title" title="Ajouter une correspondance manuellement">
        Créez une règle lorsqu'un nom de champ n'a pas été reconnu automatiquement.
      </Step>
      <form onSubmit={submit} className="mt-4 grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end" noValidate>
        <div>
          <label htmlFor={aliasId} className="text-sm font-medium text-slate-700">
            Nom alternatif <span className="font-normal text-slate-600">(ex. : montant_global)</span>
          </label>
          <div className="relative mt-1">
            <Tag
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              aria-hidden
            />
            <input
              id={aliasId}
              className="input !pl-9"
              value={alias}
              maxLength={80}
              onChange={(e) => {
                setAlias(e.target.value);
                setError("");
              }}
              placeholder="Saisir un nom alternatif…"
              aria-invalid={!!local}
              aria-describedby={hintId}
              autoComplete="off"
              required
            />
          </div>
        </div>
        <div>
          <label htmlFor={canonId} className="text-sm font-medium text-slate-700">
            Champ standard correspondant
          </label>
          <div className="relative mt-1">
            <Database
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
              aria-hidden
            />
            <select
              id={canonId}
              className="input !pl-9"
              value={canonical}
              onChange={(e) => setCanonical(e.target.value)}
              required
            >
              <option value="">Sélectionner un champ standard…</option>
              {data.categories.map((c) => (
                <optgroup key={c.label} label={c.label}>
                  {c.fields.map((f) => (
                    <option key={f} value={f}>
                      {f}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>
        </div>
        <button className="btn-primary h-[42px]" disabled={busy || !!local || !key || !canonical}>
          {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Plus size={16} aria-hidden />}
          Ajouter la correspondance
        </button>
      </form>
      <p id={hintId} className={`mt-2 text-xs ${local ? "text-red-700" : "text-slate-600"}`} aria-live="polite">
        {local ||
          (key && key !== alias.trim()
            ? `Sera enregistré sous la forme « ${key} ».`
            : "La règle sera appliquée aux prochains documents dont le type comporte le champ choisi.")}
      </p>
      {error && (
        <p role="alert" className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
    </section>
  );
}
