import { BadgeCheck, FileQuestion } from "lucide-react";

/** Confiance de LECTURE (OCR + IA) : les informations ont-elles été bien lues ?
 *  Indépendante du risque de fraude (RiskBadge) : une fausse facture peut être parfaitement lue. */
export default function ConfidenceBadge({
  value,
  verified = false,
  pending = false,
}: {
  value: number | null | undefined;
  verified?: boolean;
  pending?: boolean;
}) {
  if (pending)
    return (
      <span className="text-slate-400" title="Analyse en cours ou en erreur : pas encore de lecture">
        —
      </span>
    );
  if (verified) {
    return (
      <span
        title="Validé par un opérateur : chaque champ a été vérifié par un humain"
        className="inline-flex items-center gap-1 text-xs font-medium text-emerald-600"
      >
        <BadgeCheck size={14} />
        Vérifié
      </span>
    );
  }
  if (value === null || value === undefined) {
    return (
      <span
        title="Aucune information extraite du document : rien à évaluer (voir l'anomalie « Aucune donnée extraite »)"
        className="inline-flex items-center gap-1 text-xs font-medium text-amber-600"
      >
        <FileQuestion size={14} />
        Aucune donnée
      </span>
    );
  }
  const pct = Math.round(value * 100);
  const tone = value >= 0.9 ? "text-emerald-600" : value >= 0.75 ? "text-amber-600" : "text-red-600";
  const dot = value >= 0.9 ? "bg-emerald-500" : value >= 0.75 ? "bg-amber-500" : "bg-red-500";
  return (
    <span
      title={`Confiance de lecture : ${pct} % (qualité de l'OCR et certitude de l'IA sur les champs lus)`}
      className={`inline-flex items-center gap-1.5 text-xs font-medium ${tone}`}
    >
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {pct}%
    </span>
  );
}
