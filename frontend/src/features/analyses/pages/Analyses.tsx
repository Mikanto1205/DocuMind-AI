import { useSearchParams } from "react-router-dom";
import { BriefcaseBusiness, Coins, FileSignature, ShoppingCart, Truck, Users, type LucideIcon } from "lucide-react";
import { ErrorBoundary } from "@/shared/components/ErrorBoundary";
import FinancialAnalysis from "@/features/finance/pages/FinancialAnalysis";
import ContractAnalysis from "@/features/contracts/pages/ContractAnalysis";
import HrAnalysis from "@/features/hr/HrAnalysis";
import PurchaseAnalysis from "@/features/purchases/PurchaseAnalysis";
import DeliveryAnalysis from "@/features/deliveries/DeliveryAnalysis";

type PillarKey = "finance" | "contrats" | "rh" | "achats" | "livraisons";
const PILLARS: [PillarKey, string, LucideIcon][] = [
  ["finance", "Analyse financière", Coins],
  ["contrats", "Analyse des contrats", FileSignature],
  ["rh", "Analyse RH", Users],
  ["achats", "Analyse des achats", ShoppingCart],
  ["livraisons", "Analyse des livraisons", Truck],
];

/** Page centrale des analyses métier : un pilier par onglet, sur le modèle de « Qualité & conformité ».
 * Le pilier actif est porté par l'adresse (?pilier=…) : conservé au rechargement et au retour arrière. */
export default function Analyses() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("pilier") as PillarKey | null;
  const tab: PillarKey = PILLARS.some(([k]) => k === asked) ? (asked as PillarKey) : "finance";
  const select = (k: PillarKey) => setParams({ pilier: k }, { replace: false });

  return (
    <div className="fit-page space-y-5 fit:space-y-3">
      <div className="page-hero fit-compact">
        <h1 className="relative z-10 flex items-center gap-2 text-2xl font-bold fit:text-xl">
          <BriefcaseBusiness size={26} />
          Analyses spécialisées
        </h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100 fit:mt-0">
          Analyses métier des documents traités : finances, contrats, ressources humaines, achats et livraisons.
        </p>
      </div>
      <div className="flex gap-2 overflow-x-auto" role="tablist" aria-label="Piliers d'analyse">
        {PILLARS.map(([k, label, Icon]) => (
          <button
            key={k}
            role="tab"
            id={`pilier-${k}`}
            aria-selected={tab === k}
            aria-controls="pilier-contenu"
            onClick={() => select(k)}
            className={`chip shrink-0 ${tab === k ? "chip-on" : ""}`}
          >
            <Icon size={14} />
            {label}
          </button>
        ))}
      </div>
      <div
        key={tab}
        id="pilier-contenu"
        role="tabpanel"
        aria-labelledby={`pilier-${tab}`}
        className="fit-fill animate-fade"
      >
        <ErrorBoundary label="ce pilier">
          {tab === "finance" && <FinancialAnalysis />}
          {tab === "contrats" && <ContractAnalysis />}
          {tab === "rh" && <HrAnalysis onBack={() => select("finance")} />}
          {tab === "achats" && <PurchaseAnalysis />}
          {tab === "livraisons" && <DeliveryAnalysis />}
        </ErrorBoundary>
      </div>
    </div>
  );
}
