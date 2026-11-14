import { LimitPicker } from "@/shared/components/LimitPicker";

const PERIOD_PRESETS = [7, 30, 90];
const MAX_DAYS = 365;

interface Props {
  rows?: number | null;
  onRows?: (rows: number | null) => void;
  shown?: number;
  total?: number;
  capped?: boolean;
  days?: number | null;
  onDays?: (days: number | null) => void;
}

/** Barre au-dessus d'un tableau : période couverte (le nombre de lignes est géré par la pagination). */
export function TableLimits({ days = null, onDays }: Props) {
  // Si on ne gère pas la période, on n'affiche rien du tout
  if (!onDays) return null;

  return (
    <div className="no-print flex flex-wrap items-center justify-end gap-3 text-sm text-slate-500">
      <div className="flex flex-wrap items-center gap-2">
        <LimitPicker
          value={days}
          onChange={onDays}
          presets={PERIOD_PRESETS}
          presetLabel={(d) => `${d} derniers jours`}
          allLabel="Toute la période"
          unit="derniers jours"
          max={MAX_DAYS}
          ariaLabel="Période du tableau"
        />
      </div>
    </div>
  );
}
