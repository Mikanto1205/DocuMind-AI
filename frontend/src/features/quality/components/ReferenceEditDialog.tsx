import { useState, type FormEvent } from "react";
import { Dialog } from "@/shared/components/Dialog";
import { errMsg } from "@/shared/api/client";
import { humanize } from "@/shared/utils";
import type { RefCase } from "@/features/quality/types";
import { displayName } from "@/features/quality/refTypes";

/** Correction de la vérité terrain d'un cas : seules les valeurs changées sont envoyées ; vide = champ retiré. */
export function ReferenceEditDialog({
  item,
  onSave,
  onClose,
}: {
  item: RefCase;
  onSave: (values: Record<string, string>) => Promise<void>;
  onClose: () => void;
}) {
  const [values, setValues] = useState<Record<string, string>>(item.expected ?? {});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = Object.fromEntries(Object.entries(values).filter(([k, v]) => v.trim() !== (item.expected ?? {})[k]));
  const kept = Object.values(values).filter((v) => v.trim()).length;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave(changed);
      onClose();
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog title={`Modifier les valeurs · ${displayName(item.name)}`} onClose={onClose} width="max-w-2xl">
      <form onSubmit={submit} className="space-y-4">
        <p className="text-xs text-slate-500">
          Ces valeurs servent de vérité terrain aux évaluations ; le document source n'est pas modifié. Videz une valeur
          pour retirer le champ du cas.
        </p>
        <div className="grid max-h-[50vh] gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
          {Object.keys(item.expected ?? {}).map((k) => (
            <label key={k} className="block">
              <span className="text-xs font-medium text-slate-600">{humanize(k)}</span>
              <input
                className={`input mt-1 ${k in changed ? "!border-blue-400 !bg-blue-50/40" : ""}`}
                dir="auto"
                maxLength={2000}
                value={values[k]}
                onChange={(e) => setValues({ ...values, [k]: e.target.value })}
              />
            </label>
          ))}
        </div>
        {kept === 0 && <p className="text-sm text-red-600">Un cas doit garder au moins un champ.</p>}
        {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs text-slate-500">{Object.keys(changed).length} champ(s) modifié(s)</span>
          <div className="flex gap-2">
            <button type="button" className="btn-secondary" onClick={onClose}>
              Annuler
            </button>
            <button className="btn-primary" disabled={busy || kept === 0 || Object.keys(changed).length === 0}>
              Enregistrer
            </button>
          </div>
        </div>
      </form>
    </Dialog>
  );
}
