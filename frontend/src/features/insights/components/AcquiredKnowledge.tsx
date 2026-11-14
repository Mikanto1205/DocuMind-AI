import { useState } from "react";
import { Link } from "react-router-dom";
import {
  ChevronRight,
  File,
  FileSignature,
  FileText,
  PieChart,
  Receipt,
  ShoppingCart,
  Truck,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import type { KnowledgeByType } from "@/features/insights/types";
import { typeLabel } from "@/shared/utils";

const ICONS: Record<string, [LucideIcon, string]> = {
  facture: [FileText, "bg-blue-50 text-blue-600"],
  bon_livraison: [Truck, "bg-emerald-50 text-emerald-600"],
  bon_commande: [ShoppingCart, "bg-violet-50 text-violet-600"],
  contrat: [FileSignature, "bg-orange-50 text-orange-600"],
  recu: [Receipt, "bg-teal-50 text-teal-600"],
  cv: [UserRound, "bg-pink-50 text-pink-600"],
};
const COLLAPSED = 4;

/** Exemples validés par type, réutilisés par l'extraction pour les types envoyés à l'IA. */
export function AcquiredKnowledge() {
  const { data, loading, error } = useFetch<KnowledgeByType[]>("/insights/learning/knowledge-by-type");
  const [all, setAll] = useState(false);
  const rows = data ? (all ? data : data.slice(0, COLLAPSED)) : [];

  return (
    <div className="h-full bg-white rounded-xl border border-slate-200 shadow-sm p-5">
      {/* En-tête */}
      <div className="mb-4 flex items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-slate-900 text-lg">
          <PieChart size={18} className="text-blue-600" />
          Connaissances acquises
        </h3>
        {data && data.length > COLLAPSED && (
          <button
            type="button"
            className="text-xs font-medium text-blue-600 hover:underline"
            onClick={() => setAll(!all)}
          >
            {all ? "Réduire" : `Voir tout (${data.length})`}
          </button>
        )}
      </div>

      {/* Gestion des états */}
      {error && <p className="text-sm text-red-600">{error}</p>}
      {loading && !data && <div className="shimmer h-40 rounded-lg" />}

      {data?.length === 0 && (
        <p className="rounded-lg bg-slate-50 p-4 text-center text-sm text-slate-500">
          Aucun document validé pour l'instant : chaque document validé devient un exemple.
        </p>
      )}

      {/* Liste des connaissances */}
      <ul className="space-y-1">
        {rows.map((k) => {
          const [Icon, tone] = ICONS[k.doc_type] ?? [File, "bg-slate-100 text-slate-600"];
          return (
            <li key={k.doc_type}>
              <Link
                to={`/documents?doc_type=${k.doc_type}`}
                className="flex items-center gap-3 rounded-lg p-2 transition hover:bg-slate-50"
              >
                {/* Icône */}
                <span className={`shrink-0 rounded-lg p-2 ${tone}`}>
                  <Icon size={18} />
                </span>

                {/* Texte (Titre + Sous-titre) */}
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-slate-800">
                    {typeLabel(k.doc_type, k.label)}
                  </span>
                  <span className="block truncate text-xs text-slate-500">
                    {k.utilise_par_ia
                      ? `${k.integres} utilisé(s) par l'IA · ${k.corriges} corrigé(s)`
                      : "Traité en local : exemples non transmis à l'IA"}
                    {k.cas_reference > 0 && ` · ${k.cas_reference} cas de référence`}
                  </span>
                </span>

                {/* Nombre + Flèche (alignés à droite) */}
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-lg font-bold tabular-nums text-slate-900">{k.exemples}</span>
                  <ChevronRight size={16} className="text-slate-400" />
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
