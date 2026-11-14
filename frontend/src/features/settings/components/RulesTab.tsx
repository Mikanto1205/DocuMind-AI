import { useState, type FormEvent } from "react";
import { useDocTypes } from "@/features/documents/hooks/useDocTypes";
import { TableLimits } from "@/shared/components/TableLimits";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import type { Rule } from "@/features/settings/types";
import { limitRows, typeLabel } from "@/shared/utils";

const OPS: Record<string, string> = {
  lte: "≤ (inférieur ou égal)",
  lt: "< (inférieur)",
  gte: "≥ (supérieur ou égal)",
  gt: "> (supérieur)",
  eq: "= (égal)",
  regex: "Format (regex)",
  required: "Obligatoire",
};
const EMPTY = { name: "", doc_type: "facture", field: "", operator: "lte", value: "", severity: "moyenne" };

export default function RulesTab({ canEdit }: { canEdit: boolean }) {
  const { data, reload } = useFetch<Rule[]>("/rules");
  const [form, setForm] = useState(EMPTY);
  const types = useDocTypes();
  const [err, setErr] = useState("");
  const [rows, setRows] = useState<number | null>(25);
  const visible = limitRows(data ?? [], rows);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/rules", { ...form, value: form.value || null });
      setForm(EMPTY);
      setErr("");
      reload();
    } catch (x) {
      setErr(errMsg(x));
    }
  };
  const toggle = async (r: Rule) => {
    await api.patch(`/rules/${r.id}`, { active: !r.active });
    reload();
  };
  const remove = async (r: Rule) => {
    if (window.confirm(`Supprimer « ${r.name} » ?`)) {
      await api.delete(`/rules/${r.id}`);
      reload();
    }
  };

  return (
    <div className="grid gap-6 xl:grid-cols-3">
      <div className="space-y-3 xl:col-span-2">
        <TableLimits rows={rows} onRows={setRows} shown={visible.length} total={data?.length} />
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th">Règle</th>
                <th className="th">Condition</th>
                <th className="th">Gravité</th>
                {canEdit && <th className="th">Actions</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((r) => (
                <tr key={r.id} className={r.active ? "" : "opacity-50"}>
                  <td className="td">
                    <p className="font-medium">{r.name}</p>
                    <p className="text-xs text-slate-400">
                      {r.doc_type === "*"
                        ? "Tous types"
                        : (types.find(([k]) => k === r.doc_type)?.[1] ?? typeLabel(r.doc_type))}
                    </p>
                  </td>
                  <td className="td text-slate-600">
                    {r.field} {OPS[r.operator]?.split(" ")[0]} {r.value}
                  </td>
                  <td className="td">{r.severity}</td>
                  {canEdit && (
                    <td className="td whitespace-nowrap">
                      <button className="mr-3 text-blue-600 hover:underline" onClick={() => toggle(r)}>
                        {r.active ? "Désactiver" : "Activer"}
                      </button>
                      <button className="text-red-600 hover:underline" onClick={() => remove(r)}>
                        Supprimer
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {canEdit && (
        <form onSubmit={create} className="card space-y-3 p-4">
          <h3 className="font-semibold text-slate-900">Nouvelle règle</h3>
          <input
            className="input"
            placeholder="Nom de la règle"
            required
            minLength={3}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <select
            className="input"
            value={form.doc_type}
            onChange={(e) => setForm({ ...form, doc_type: e.target.value })}
          >
            <option value="*">Tous les types</option>
            {types.map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          <input
            className="input"
            placeholder="Champ (ex. montant_ttc)"
            required
            value={form.field}
            onChange={(e) => setForm({ ...form, field: e.target.value })}
          />
          <select
            className="input"
            value={form.operator}
            onChange={(e) => setForm({ ...form, operator: e.target.value })}
          >
            {Object.entries(OPS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
          {form.operator !== "required" && (
            <input
              className="input"
              placeholder="Valeur / motif"
              value={form.value}
              onChange={(e) => setForm({ ...form, value: e.target.value })}
            />
          )}
          <select
            className="input"
            value={form.severity}
            onChange={(e) => setForm({ ...form, severity: e.target.value })}
          >
            <option value="info">Info</option>
            <option value="moyenne">Moyenne</option>
            <option value="haute">Haute (bloque l'opérateur)</option>
          </select>
          <p className="text-xs text-slate-400">
            La règle décrit la condition qui DOIT être vraie. Sinon une anomalie est créée.
          </p>
          <button className="btn-primary w-full">Ajouter</button>
          {err && <p className="text-xs text-red-600">{err}</p>}
        </form>
      )}
    </div>
  );
}
