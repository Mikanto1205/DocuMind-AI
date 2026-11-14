import { useState } from "react";
import { Trash2 } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import { api } from "@/shared/api/client";
import type { AliasData } from "@/features/quality/types";
import { typeLabel } from "@/shared/utils";
import { Notice } from "@/features/quality/components/Notice";
import { useAct } from "@/features/quality/hooks/useAct";

export function AliasTab({ admin }: { admin: boolean }) {
  const { data, reload } = useFetch<AliasData>("/quality/aliases");
  const [alias, setAlias] = useState("");
  const [canon, setCanon] = useState("");
  const [msg, act] = useAct();
  const add = (a: string, c: string) =>
    act(async () => {
      await api.post("/quality/aliases", { alias: a, canonical: c });
      await reload();
    }, "Alias enregistré");
  return (
    <div className="space-y-5">
      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-900">Règles de mapping de champs suggérées</h3>
        <p className="text-xs text-slate-500">
          Noms de champs non standards produits par l'IA, ramenés au champ standard. {data?.builtin} alias sont
          intégrés.
        </p>
        {data?.suggestions.length === 0 && <p className="text-sm text-slate-500">Aucune suggestion pour l'instant.</p>}
        <ul className="space-y-2">
          {data?.suggestions.map((s) => (
            <li
              key={`${s.doc_type}-${s.alias}`}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-violet-200 bg-violet-50/50 p-3 text-sm"
            >
              <span>
                <code>{s.alias}</code> → <code>{s.canonical}</code>{" "}
                <span className="text-xs text-slate-500">
                  ({typeLabel(s.doc_type)}, vu {s.count} fois, similarité {Math.round(s.score * 100)}%)
                </span>
              </span>
              {admin ? (
                <button className="btn-primary !py-1.5 text-xs" onClick={() => add(s.alias, s.canonical)}>
                  Approuver
                </button>
              ) : (
                <span className="text-xs text-slate-400">Approbation par l'administrateur</span>
              )}
            </li>
          ))}
        </ul>
      </div>
      <div className="card space-y-3 p-4">
        <h3 className="font-semibold text-slate-900">Alias approuvés</h3>
        <ul className="divide-y divide-slate-100 text-sm">
          {data?.learned.length === 0 && <li className="py-2 text-slate-500">Aucun alias appris.</li>}
          {data?.learned.map((a) => (
            <li key={a.id} className="flex items-center justify-between py-2">
              <span>
                <code>{a.alias}</code> → <code>{a.canonical}</code>
              </span>
              {admin && (
                <button
                  className="rounded p-1 hover:bg-slate-100"
                  aria-label="Supprimer"
                  onClick={() =>
                    act(async () => {
                      await api.delete(`/quality/aliases/${a.id}`);
                      await reload();
                    }, "Alias supprimé")
                  }
                >
                  <Trash2 size={15} />
                </button>
              )}
            </li>
          ))}
        </ul>
        {admin && (
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              className="input"
              placeholder="Nom variant (ex. montant_global)"
              value={alias}
              onChange={(e) => setAlias(e.target.value)}
            />
            <select
              className="input"
              value={canon}
              onChange={(e) => setCanon(e.target.value)}
              aria-label="Champ standard"
            >
              <option value="">Champ standard…</option>
              {data?.canonical.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <button className="btn-primary shrink-0" disabled={!alias || !canon} onClick={() => add(alias, canon)}>
              Ajouter
            </button>
          </div>
        )}
        <Notice msg={msg} />
      </div>
    </div>
  );
}
