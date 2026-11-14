import { useState } from "react";
import { TrendingUp } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { ActivityTab } from "@/features/insights/components/ActivityTab";
import { EvaluationTab } from "@/features/insights/components/EvaluationTab";
import { LearningTab } from "@/features/insights/components/LearningTab";

export default function Insights() {
  const { user } = useAuth();
  const canLearn = user?.role === "admin" || user?.role === "superviseur";

  const tabs = [
    ["activity", "Activité"], // <-- Modifié ici
    ...(canLearn ? [["learning", "Apprentissage"]] : []),
    ["eval", "Rapport d'évaluation"],
  ];

  const [tab, setTab] = useState("activity"); // <-- Modifié ici

  return (
    <div className="space-y-5">
      <div className="page-hero">
        <h1 className="relative z-10 flex items-center gap-2 text-2xl font-bold">
          <TrendingUp size={26} />
          Analytique & activité documentaire
        </h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Flux en temps réel des documents, statistiques opérationnelles et performance du modèle.
        </p>
      </div>
      <div className="no-print flex gap-2 overflow-x-auto" role="tablist">
        {tabs.map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`chip ${tab === k ? "chip-on" : ""}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div key={tab} className="animate-fade">
        {/* Modifié ici */}
        {tab === "activity" && <ActivityTab />}
        {tab === "learning" && canLearn && <LearningTab />}
        {tab === "eval" && <EvaluationTab />}
      </div>
    </div>
  );
}
