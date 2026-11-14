import { useState } from "react";
import { BadgeCheck, Database, FileJson, FlaskConical, Link2, ShieldCheck, Wand2, type LucideIcon } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { AliasTab } from "@/features/quality/components/AliasTab";
import { ErpTab } from "@/features/quality/components/ErpTab";
import { FinetuneTab } from "@/features/quality/components/FinetuneTab";
import { IntegrityTab } from "@/features/quality/components/IntegrityTab";
import { ReferenceTab } from "@/features/quality/components/ReferenceTab";
import { VectorTab } from "@/features/quality/components/VectorTab";

export default function Quality() {
  const { user } = useAuth();
  const manage = user?.role === "admin" || user?.role === "superviseur";
  const admin = user?.role === "admin";
  const tabs: [string, string, LucideIcon, boolean][] = [
    ["ref", "Jeu de référence", FlaskConical, true],
    ["audit", "Audit & intégrité", ShieldCheck, true],
    ["vector", "Recherche vectorielle", Database, manage],
    ["alias", "Alias de champs", Wand2, manage],
    ["erp", "Modèles ERP", Link2, manage],
    ["ft", "Export fine-tuning", FileJson, admin],
  ];
  const [tab, setTab] = useState("ref");
  return (
    <div className="space-y-5">
      <div className="page-hero">
        <h1 className="relative z-10 flex items-center gap-2 text-2xl font-bold">
          <BadgeCheck size={26} />
          Qualité & conformité
        </h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Jeu de référence, validation avant adoption d'un modèle, intégrité de l'audit, recherche vectorielle et
          connecteurs.
        </p>
      </div>
      <div className="flex gap-2 overflow-x-auto" role="tablist">
        {tabs
          .filter((t) => t[3])
          .map(([k, label, Icon]) => (
            <button
              key={k}
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={`chip ${tab === k ? "chip-on" : ""}`}
            >
              <Icon size={14} />
              {label}
            </button>
          ))}
      </div>
      <div key={tab} className="animate-fade">
        {tab === "ref" && <ReferenceTab manage={manage} />}
        {tab === "audit" && <IntegrityTab admin={admin} />}
        {tab === "vector" && manage && <VectorTab />}
        {tab === "alias" && manage && <AliasTab admin={admin} />}
        {tab === "erp" && manage && <ErpTab admin={admin} />}
        {tab === "ft" && admin && <FinetuneTab />}
      </div>
    </div>
  );
}
