import { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import type { Integration } from "@/features/integrations/types";

/** Champ cible → champ source DocuMind proposé (avec son score de confiance s'il est suggéré). */
type MapState = Record<string, { source: string | null; score?: number }>;

export function MappingEditor({ integ, onSaved }: { integ: Integration; onSaved: () => void }) {
  const [targets, setTargets] = useState("");
  const [sources, setSources] = useState<string[]>([]);
  const [map, setMap] = useState<MapState>({});
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (integ.mapping) setMap(Object.fromEntries(Object.entries(integ.mapping).map(([k, v]) => [k, { source: v }])));
  }, [integ.mapping]);

  const suggest = async () => {
    try {
      const list = targets
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const r = await api.post(`/integrations/${integ.id}/suggest-mapping`, {
        targets: list.length ? list : null,
      });
      setSources(r.data.sources);
      setMap(r.data.mapping);
      setMsg(null);
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  };

  const save = async () => {
    const mapping = Object.fromEntries(
      Object.entries(map)
        .filter(([, v]) => v.source)
        .map(([k, v]) => [k, v.source]),
    );
    try {
      await api.patch(`/integrations/${integ.id}`, { mapping });
      setMsg({ ok: true, text: "Mapping enregistré" });
      onSaved();
    } catch (e) {
      setMsg({ ok: false, text: errMsg(e) });
    }
  };

  const options = sources.length
    ? sources
    : Array.from(
        new Set(
          Object.values(map)
            .map((v) => v.source)
            .filter(Boolean) as string[],
        ),
      );

  return (
    <div className="mt-3 space-y-2 rounded-lg bg-slate-50 p-3">
      <p className="text-xs font-medium text-slate-600">Correspondance des champs (schéma de votre système)</p>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input
          className="input"
          placeholder="Champs cibles : supplier, total, due_date… (vide = modèle par défaut)"
          value={targets}
          onChange={(e) => setTargets(e.target.value)}
        />
        <button className="btn-secondary shrink-0" onClick={suggest}>
          <Sparkles size={15} /> Proposer
        </button>
      </div>
      {Object.entries(map).map(([target, v]) => (
        <div key={target} className="flex items-center gap-2 text-xs">
          <span className="w-2/5 truncate font-mono text-slate-700" title={target}>
            {target}
          </span>
          <span className="text-slate-400">←</span>
          <select
            className="input !py-1"
            value={v.source ?? ""}
            onChange={(e) => setMap({ ...map, [target]: { ...v, source: e.target.value || null } })}
          >
            <option value="">— ignorer —</option>
            {options.map((o) => (
              <option key={o} value={o}>
                {o}
              </option>
            ))}
          </select>
          {v.score !== undefined && (
            <span className="w-9 shrink-0 text-right tabular-nums text-slate-400">{Math.round(v.score * 100)}%</span>
          )}
        </div>
      ))}
      {Object.keys(map).length > 0 && (
        <button className="btn-primary w-full" onClick={save}>
          Enregistrer le mapping
        </button>
      )}
      {msg && <p className={`text-xs ${msg.ok ? "text-emerald-600" : "text-red-600"}`}>{msg.text}</p>}
    </div>
  );
}
