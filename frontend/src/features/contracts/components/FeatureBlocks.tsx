import {
  ArrowRight,
  CalendarDays,
  ClipboardCheck,
  FileSearch,
  Scale,
  ShieldAlert,
  type LucideIcon,
} from "lucide-react";
import type { ContractOverview } from "@/features/contracts/types";

export type PanelTab = "synthese" | "clauses" | "risques" | "echeances" | "conformite" | "documents";

/** Les cinq fonctionnalités, avec leur résultat réel ; « Voir » ouvre la section correspondante de la fiche. */
export function FeatureBlocks({
  features: f,
  onOpen,
  disabled,
}: {
  features: ContractOverview["features"];
  onOpen: (tab: PanelTab) => void;
  disabled: boolean;
}) {
  const blocks: [PanelTab, LucideIcon, string, string, string][] = [
    [
      "synthese",
      FileSearch,
      "text-blue-600",
      "Extraction et identification",
      `${f.identified} / ${f.documents} document(s) entièrement identifiés (parties, dates, montant…)`,
    ],
    [
      "clauses",
      Scale,
      "text-indigo-600",
      "Clauses et obligations",
      `${f.clauses} clause(s) repérée(s) avec leur extrait`,
    ],
    [
      "risques",
      ShieldAlert,
      "text-red-600",
      "Détection des risques",
      `${f.risks} signal(s), dont ${f.high_risks} de niveau élevé`,
    ],
    [
      "echeances",
      CalendarDays,
      "text-amber-600",
      "Suivi des échéances",
      `${f.alerts} échéance(s) proche(s) à surveiller`,
    ],
    [
      "conformite",
      ClipboardCheck,
      "text-emerald-600",
      "Conformité et rapports",
      `${f.compliance_failures} contrôle(s) non conforme(s) sur ${f.compliance_checks}`,
    ],
  ];
  return (
    <section aria-label="Fonctionnalités d'analyse contractuelle">
      <h2 className="mb-2 text-lg font-semibold text-slate-900 fit:sr-only">
        Nos fonctionnalités d'analyse contractuelle
      </h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {blocks.map(([tab, Icon, tone, title, stat]) => (
          <div
            key={tab}
            className="card flex flex-col items-center gap-2 p-4 text-center fit:flex-row fit:gap-3 fit:p-2.5 fit:text-left"
          >
            <Icon size={28} className={`${tone} shrink-0 fit:h-6 fit:w-6`} aria-hidden />
            <div className="flex min-w-0 flex-1 flex-col gap-2 fit:gap-0">
              <p className="font-semibold text-slate-900 fit:truncate fit:text-sm">{title}</p>
              <p className="flex-1 text-xs text-slate-600 fit:line-clamp-1" title={stat}>
                {stat}
              </p>
            </div>
            <button
              type="button"
              className="btn-secondary !py-1.5 text-sm fit:shrink-0 fit:!px-2.5"
              onClick={() => onOpen(tab)}
              disabled={disabled}
            >
              Voir
              <ArrowRight size={14} aria-hidden />
            </button>
          </div>
        ))}
      </div>
    </section>
  );
}
