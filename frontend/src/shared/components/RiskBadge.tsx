import { ShieldAlert } from "lucide-react";

export default function RiskBadge({ score, compact = false }: { score: number; compact?: boolean }) {
  const [label, tone] =
    score >= 60
      ? ["Élevé", "bg-red-100 text-red-700"]
      : score >= 25
        ? ["Moyen", "bg-amber-100 text-amber-700"]
        : ["Faible", "bg-emerald-100 text-emerald-700"];
  return (
    <span
      title={`Risque de fraude : ${score}/100 (doublons, RIB modifié, montants anormaux, modèle de détection). Indépendant de la confiance de lecture.`}
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${tone}`}
    >
      <ShieldAlert size={13} /> {compact ? score : `Fraude : ${label.toLowerCase()} · ${score}`}
    </span>
  );
}
