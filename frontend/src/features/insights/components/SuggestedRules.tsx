import { Link } from "react-router-dom";
import { ArrowRight, Lightbulb } from "lucide-react";

/** Résumé : les suggestions de règles s'examinent dans Paramètres › Règles métier (une seule procédure). */
export function SuggestedRules({ pending }: { pending: number }) {
  return (
    <section className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3">
      <p className="flex items-center gap-2 text-sm text-slate-700">
        <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-violet-50 text-violet-600">
          <Lightbulb size={18} aria-hidden />
        </span>
        <span>
          <b className="text-slate-900">
            {pending
              ? `${pending} suggestion${pending > 1 ? "s" : ""} de règle en attente`
              : "Aucune suggestion de règle en attente"}
          </b>
          <span className="block text-xs text-slate-500">
            Issues de l'analyse automatique des documents et des corrections ; décision par un administrateur.
          </span>
        </span>
      </p>
      <Link
        to="/settings?tab=rules"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-violet-700 hover:underline"
      >
        Gestion des règles métier
        <ArrowRight size={15} aria-hidden />
      </Link>
    </section>
  );
}
