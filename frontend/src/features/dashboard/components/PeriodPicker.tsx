import { LimitPicker } from "@/shared/components/LimitPicker";

const PRESETS = [7, 30, 90];
const MAX_DAYS = 365; // borne de l'API (/dashboard/stats, /savings)

/** Période d'analyse du tableau de bord : choix rapide (7, 30, 90 jours) ou nombre de jours saisi (1 à 365). */
export function PeriodPicker({ days, onChange }: { days: number; onChange: (days: number) => void }) {
  return (
    <LimitPicker
      tone="hero"
      value={days}
      onChange={(d) => d !== null && onChange(d)}
      presets={PRESETS}
      presetLabel={(d) => `${d} derniers jours`}
      unit="derniers jours"
      max={MAX_DAYS}
      ariaLabel="Période"
    />
  );
}
