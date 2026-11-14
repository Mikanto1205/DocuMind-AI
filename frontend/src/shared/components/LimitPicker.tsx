import { useEffect, useState } from "react";

interface Props {
  /** Valeur en cours ; null = pas de limite (nécessite `allLabel`). */
  value: number | null;
  onChange: (value: number | null) => void;
  presets: number[];
  presetLabel: (value: number) => string;
  allLabel?: string;
  /** Texte affiché après la saisie personnalisée : « derniers jours », « lignes ». */
  unit: string;
  max: number;
  ariaLabel: string;
  /** « hero » : texte blanc, pour un bandeau de couleur. */
  tone?: "light" | "hero";
}

const MIN = 1;
const ALL = "all";
const CUSTOM = "custom";

/** Choix rapide d'une limite, « sans limite » ou valeur saisie : même menu pour les périodes et les lignes. */
export function LimitPicker({ value, onChange, presets, presetLabel, allLabel, unit, max, ariaLabel, tone }: Props) {
  const hero = tone === "hero";
  const [custom, setCustom] = useState(value !== null && !presets.includes(value));
  const [draft, setDraft] = useState(String(value ?? presets[0]));
  const typed = Number(draft);
  const valid = Number.isInteger(typed) && typed >= MIN && typed <= max;

  // Saisie appliquée après une courte pause : pas de rechargement à chaque chiffre tapé
  useEffect(() => {
    if (!custom || !valid || typed === value) return;
    const t = setTimeout(() => onChange(typed), 500);
    return () => clearTimeout(t);
  }, [custom, valid, typed, value, onChange]);

  const field = hero
    ? "input relative z-10 border-white/30 bg-white/10 text-white focus:border-white focus:ring-white/20"
    : "input !py-1.5";
  const optionClass = hero ? "text-slate-900" : undefined;
  const selected = custom ? CUSTOM : value === null ? ALL : String(value);

  return (
    <div className={`flex flex-wrap items-center gap-2 ${hero ? "relative z-10" : ""}`}>
      <select
        className={`${field} !w-auto`}
        value={selected}
        aria-label={ariaLabel}
        onChange={(e) => {
          const next = e.target.value;
          setCustom(next === CUSTOM);
          if (next === CUSTOM) setDraft(String(value ?? presets[0]));
          else onChange(next === ALL ? null : Number(next));
        }}
      >
        {presets.map((p) => (
          <option key={p} value={p} className={optionClass}>
            {presetLabel(p)}
          </option>
        ))}
        {allLabel && (
          <option value={ALL} className={optionClass}>
            {allLabel}
          </option>
        )}
        <option value={CUSTOM} className={optionClass}>
          Personnalisé…
        </option>
      </select>
      {custom && (
        <label className={`flex items-center gap-2 text-sm ${hero ? "text-white" : "text-slate-600"}`}>
          <input
            type="number"
            inputMode="numeric"
            min={MIN}
            max={max}
            step={1}
            autoFocus
            className={`${field} !w-24 ${valid ? "" : "!border-red-300 !ring-red-300/40"}`}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && valid && onChange(typed)}
            aria-label={`Nombre : ${unit}`}
            aria-invalid={!valid}
          />
          {unit}
          {!valid && (
            <span className={`text-xs ${hero ? "text-red-200" : "text-red-600"}`}>
              entre {MIN} et {max}
            </span>
          )}
        </label>
      )}
    </div>
  );
}
