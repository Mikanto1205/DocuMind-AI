import { useId, useState } from "react";
import { ArrowLeft, Plus, Trash2 } from "lucide-react";
import type { ErpField, FieldType, MappingRow, SourceField } from "@/features/integrations/types";

const TYPE_SHORT: Record<FieldType, string> = {
  texte: "Texte",
  nombre: "Nombre",
  date: "Date",
  devise: "Devise",
  tiers: "Tiers",
};

/** Éditeur de correspondances, commun à « Modèles ERP » et à « Données & intégrations ».
 * - Odoo / Dolibarr (fields non vide) : champs ERP imposés par le connecteur ; type et obligation fixés.
 * - JSON : champs ERP libres (nom, type, obligation).
 * Les sources proposées sont les champs standards du type de document et les champs réellement extraits. */
export function RowsEditor({
  rows,
  onChange,
  fields,
  sources,
  types,
  readOnly = false,
  base,
}: {
  rows: MappingRow[];
  onChange: (rows: MappingRow[]) => void;
  fields: ErpField[];
  sources: SourceField[];
  types: { id: FieldType; label: string }[];
  readOnly?: boolean;
  /** Lignes du modèle d'origine : une ligne différente est signalée « adaptée ». */
  base?: MappingRow[] | null;
}) {
  const fixed = fields.length > 0;
  const [adding, setAdding] = useState("");
  const addId = useId();
  const standard = sources.filter((s) => s.standard);
  const observed = sources.filter((s) => !s.standard);
  const known = new Set(sources.map((s) => s.name));
  const optional = fields.filter((f) => !rows.some((r) => r.target === f.target));
  const baseOf = new Map((base ?? []).map((r) => [r.target, r]));

  const set = (i: number, patch: Partial<MappingRow>) =>
    onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const remove = (i: number) => onChange(rows.filter((_, j) => j !== i));
  const add = () => {
    if (fixed) {
      const f = fields.find((x) => x.target === adding);
      if (f) onChange([...rows, { ...f, source: null }]);
      setAdding("");
    } else {
      onChange([...rows, { target: "", source: null, type: "texte", required: false, label: "" }]);
    }
  };

  return (
    <div>
      <div className="overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Correspondances entre les champs de l'ERP et les champs DocuMind</caption>
          <thead className="bg-slate-50 text-xs text-slate-600">
            <tr className="hidden sm:table-row">
              <th scope="col" className="px-3 py-2 font-semibold">
                Champ ERP
              </th>
              <th scope="col" className="hidden w-px px-1 py-2 sm:table-cell">
                <span className="sr-only">alimenté par</span>
              </th>
              <th scope="col" className="px-3 py-2 font-semibold">
                Champ DocuMind
              </th>
              <th scope="col" className="hidden px-3 py-2 font-semibold md:table-cell">
                Type
              </th>
              {!readOnly && (
                <th scope="col" className="w-px px-2 py-2">
                  <span className="sr-only">Actions</span>
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={5} className="px-3 py-5 text-center text-slate-600">
                  Aucune correspondance.
                </td>
              </tr>
            )}
            {rows.map((r, i) => {
              const ref = baseOf.get(r.target);
              const adapted =
                base && (!ref || ref.source !== r.source || ref.type !== r.type || ref.required !== r.required);
              const missing = r.required && !r.source;
              return (
                <tr
                  key={i}
                  className={`relative flex flex-col border-t border-slate-100 align-top first:border-t-0 sm:table-row sm:first:border-t ${missing ? "bg-red-50/50" : ""}`}
                >
                  <td className="block px-3 py-2 pr-11 sm:table-cell sm:pr-3">
                    {fixed || readOnly ? (
                      <code className="font-semibold text-slate-900">{r.target}</code>
                    ) : (
                      <input
                        className="input !py-1.5 font-mono text-xs"
                        value={r.target}
                        maxLength={80}
                        onChange={(e) => set(i, { target: e.target.value.trim() })}
                        aria-label={`Nom du champ ERP, ligne ${i + 1}`}
                        placeholder="nom_du_champ"
                      />
                    )}
                    <div className="mt-0.5 flex flex-wrap gap-1 text-xs">
                      {r.required && <span className="rounded bg-red-100 px-1.5 text-red-800">Obligatoire</span>}
                      {adapted && <span className="rounded bg-violet-100 px-1.5 text-violet-800">Adapté</span>}
                      {r.label && <span className="text-slate-600">{r.label}</span>}
                    </div>
                  </td>
                  <td className="hidden px-1 py-3 text-slate-400 sm:table-cell" aria-hidden>
                    <ArrowLeft size={16} />
                  </td>
                  <td className="block px-3 pb-3 sm:table-cell sm:py-2">
                    {readOnly ? (
                      r.source ? (
                        <code className="text-slate-800">{r.source}</code>
                      ) : (
                        <span className="text-slate-500">non envoyé</span>
                      )
                    ) : (
                      <select
                        className={`input !py-1.5 text-sm ${missing ? "!border-red-400" : ""}`}
                        value={r.source ?? ""}
                        onChange={(e) => set(i, { source: e.target.value || null })}
                        aria-label={`Champ DocuMind pour ${r.target || `la ligne ${i + 1}`}`}
                        aria-invalid={missing}
                      >
                        <option value="">{r.required ? "— à choisir (obligatoire) —" : "— ne pas envoyer —"}</option>
                        <optgroup label="Champs standards du type de document">
                          {standard.map((s) => (
                            <option key={s.name} value={s.name}>
                              {s.name}
                              {s.count ? ` · lu ${s.count} fois` : " · jamais extrait"}
                            </option>
                          ))}
                        </optgroup>
                        {observed.length > 0 && (
                          <optgroup label="Autres champs extraits des documents">
                            {observed.map((s) => (
                              <option key={s.name} value={s.name}>
                                {s.name} · lu {s.count} fois
                              </option>
                            ))}
                          </optgroup>
                        )}
                        {r.source && !known.has(r.source) && <option value={r.source}>{r.source} (autre type)</option>}
                      </select>
                    )}
                    {!fixed && !readOnly && (
                      <div className="mt-1.5 md:hidden">
                        <TypeControls row={r} index={i} types={types} onSet={(patch) => set(i, patch)} />
                      </div>
                    )}
                  </td>
                  <td className="hidden px-3 py-2 md:table-cell">
                    {fixed || readOnly ? (
                      <span className="text-slate-700">{TYPE_SHORT[r.type]}</span>
                    ) : (
                      <TypeControls row={r} index={i} types={types} onSet={(patch) => set(i, patch)} />
                    )}
                  </td>
                  {!readOnly && (
                    <td className="absolute right-1 top-1 px-2 py-1 sm:static sm:table-cell sm:py-2">
                      {(!fixed || !r.required) && (
                        <button
                          type="button"
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-red-700"
                          onClick={() => remove(i)}
                          aria-label={`Retirer ${r.target || `la ligne ${i + 1}`}`}
                        >
                          <Trash2 size={15} />
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {!readOnly && (fixed ? optional.length > 0 : rows.length < 60) && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {fixed && (
            <>
              <label htmlFor={addId} className="sr-only">
                Champ facultatif à ajouter
              </label>
              <select
                id={addId}
                className="input !w-auto !py-1.5 text-sm"
                value={adding}
                onChange={(e) => setAdding(e.target.value)}
              >
                <option value="">Ajouter un champ facultatif…</option>
                {optional.map((f) => (
                  <option key={f.target} value={f.target}>
                    {f.target} — {f.label}
                  </option>
                ))}
              </select>
            </>
          )}
          <button type="button" className="btn-secondary !py-1.5" onClick={add} disabled={fixed && !adding}>
            <Plus size={15} aria-hidden />
            Ajouter {fixed ? "" : "une correspondance"}
          </button>
        </div>
      )}
    </div>
  );
}

function TypeControls({
  row,
  index,
  types,
  onSet,
}: {
  row: MappingRow;
  index: number;
  types: { id: FieldType; label: string }[];
  onSet: (patch: Partial<MappingRow>) => void;
}) {
  return (
    <div className="flex flex-col gap-1">
      <select
        className="input !py-1.5 text-sm"
        value={row.type}
        onChange={(e) => onSet({ type: e.target.value as FieldType })}
        aria-label={`Type attendu pour ${row.target || `la ligne ${index + 1}`}`}
      >
        {types.map((t) => (
          <option key={t.id} value={t.id}>
            {TYPE_SHORT[t.id]}
          </option>
        ))}
      </select>
      <label className="flex items-center gap-1.5 text-xs text-slate-700">
        <input type="checkbox" checked={row.required} onChange={(e) => onSet({ required: e.target.checked })} />
        Obligatoire
      </label>
    </div>
  );
}

/** Liste de messages (erreurs bloquantes ou avertissements) renvoyés par la validation du serveur. */
export function Messages({ errors, warnings }: { errors: string[]; warnings: string[] }) {
  if (!errors.length && !warnings.length) return null;
  return (
    <div className="space-y-2 text-sm">
      {errors.length > 0 && (
        <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
          <p className="font-medium">À corriger avant l'enregistrement :</p>
          <ul className="mt-1 list-inside list-disc">
            {errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      )}
      {warnings.length > 0 && (
        <div className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">
          <p className="font-medium">À vérifier (non bloquant) :</p>
          <ul className="mt-1 list-inside list-disc">
            {warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
