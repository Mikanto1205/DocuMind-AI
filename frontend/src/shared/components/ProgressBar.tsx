interface Props {
  value: number; // 0 à 100
  label?: string;
  tone?: "blue" | "emerald" | "amber" | "red";
  animated?: boolean; // reflets et rayures tant que ce n'est pas terminé
  showValue?: boolean;
}

const TONES = {
  blue: "bg-gradient-to-r from-blue-500 to-violet-500",
  emerald: "bg-gradient-to-r from-emerald-400 to-emerald-600",
  amber: "bg-gradient-to-r from-amber-400 to-amber-600",
  red: "bg-gradient-to-r from-red-400 to-red-600",
};

export default function ProgressBar({ value, label, tone = "blue", animated = true, showValue = true }: Props) {
  const v = Math.max(0, Math.min(100, Math.round(value)));
  const done = v >= 100;
  return (
    <div>
      {(label || showValue) && (
        <div className="mb-1 flex items-center justify-between text-xs text-slate-600">
          <span>{label}</span>
          {showValue && <span className="font-semibold tabular-nums">{v}%</span>}
        </div>
      )}
      <div
        className="dm-track dm-track-light h-2.5"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={v}
        aria-label={label ?? "Progression"}
      >
        <div
          className={`dm-fill ${TONES[done ? "emerald" : tone]} ${animated && !done ? "dm-stripes" : ""} ${done ? "dm-fill-done" : ""}`}
          style={{ width: `${v}%` }}
        />
      </div>
    </div>
  );
}
