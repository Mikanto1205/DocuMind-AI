import { useEffect, useState } from "react";
import type { LucideIcon } from "lucide-react";

function useCountUp(target: number, decimals: number, ms = 800) {
  const [v, setV] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setV(target);
      return;
    }
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      const p = Math.min(1, (now - t0) / ms);
      setV(target * (1 - Math.pow(1 - p, 3)));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return v.toFixed(decimals);
}

interface Props {
  label: string;
  value: string;
  hint?: string;
  icon: LucideIcon;
  tone?: string;
}

export default function StatCard({ label, value, hint, icon: Icon, tone = "bg-blue-50 text-blue-600" }: Props) {
  const m = value.match(/^(\d+(?:[.,]\d+)?)(.*)$/);
  const num = m ? parseFloat(m[1].replace(",", ".")) : 0;
  const decimals = m ? (m[1].split(/[.,]/)[1]?.length ?? 0) : 0;
  const animated = useCountUp(num, decimals);

  return (
    <div className="card flex h-full flex-col justify-start p-5 shadow-sm transition-shadow hover:shadow-md fit:p-3.5">
      {/* Haut de la carte : Label + Valeur à gauche, Icône à droite */}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-slate-500">{label}</p>
          {/* J'ai allégé la typo ici : text-2xl au lieu de text-3xl, et font-bold au lieu de extrabold */}
          <p className="mt-1.5 text-2xl font-bold tabular-nums text-slate-900">{m ? `${animated}${m[2]}` : value}</p>
        </div>
        <div className={`shrink-0 rounded-xl p-2 transition-transform duration-300 hover:scale-110 ${tone}`}>
          <Icon size={18} />
        </div>
      </div>

      {/* Bas de la carte : Hint sans trait de séparation */}
      {hint && <p className="mt-2 text-xs text-slate-400 line-clamp-2">{hint}</p>}
    </div>
  );
}
