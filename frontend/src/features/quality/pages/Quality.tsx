import { useState } from "react";
import {
  ArrowLeftRight,
  BadgeCheck,
  ClipboardCheck,
  Database,
  FileJson,
  FlaskConical,
  Link2,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { ErrorBoundary } from "@/shared/components/ErrorBoundary";
import { HarmonizationTab } from "@/features/quality/components/harmonization/HarmonizationTab";
import { ErpTemplatesTab } from "@/features/quality/components/erp/ErpTemplatesTab";
import { FinetuneTab } from "@/features/quality/components/finetune/FinetuneTab";
import { IntegrityTab } from "@/features/quality/components/IntegrityTab";
import { QualificationTab } from "@/features/quality/components/QualificationTab";
import { ReferenceTab } from "@/features/quality/components/ReferenceTab";
import { VectorTab } from "@/features/quality/components/VectorTab";

export default function Quality() {
  const { user } = useAuth();
  const manage = user?.role === "admin" || user?.role === "superviseur";
  const admin = user?.role === "admin";
  const tabs: [string, string, LucideIcon, boolean][] = [
    ["ref", "Jeu de référence", FlaskConical, true],
    ["qualif", "Qualification & Validation", ClipboardCheck, true],
    ["audit", "Audit & intégrité", ShieldCheck, true],
    ["vector", "Recherche vectorielle", Database, manage],
    ["alias", "Harmonisation des champs", ArrowLeftRight, manage],
    ["erp", "Modèles ERP", Link2, manage],
    ["ft", "Export fine-tuning", FileJson, admin],
  ];
  const [tab, setTab] = useState("ref");
  return (
    <div className="fit-page space-y-5 fit:space-y-3">
      <div className="page-hero fit-compact">
        <h1 className="relative z-10 flex items-center gap-2 text-2xl font-bold fit:text-xl">
          <BadgeCheck size={26} />
          Qualité & conformité
        </h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Jeu de référence, validation avant adoption d'un modèle, intégrité de l'audit, recherche vectorielle,
          harmonisation des champs et connecteurs.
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
      <div
        key={tab}
        role="tabpanel"
        tabIndex={0}
        className="fit-fill card-scroll animate-fade fit:-mx-1 fit:px-1 fit:pb-1"
      >
        <ErrorBoundary label="cet onglet">
          {tab === "ref" && <ReferenceTab manage={manage} />}
          {tab === "qualif" && <QualificationTab manage={manage} />}
          {tab === "audit" && <IntegrityTab admin={admin} />}
          {tab === "vector" && manage && <VectorTab />}
          {tab === "alias" && manage && <HarmonizationTab admin={admin} />}
          {tab === "erp" && manage && <ErpTemplatesTab admin={admin} />}
          {tab === "ft" && admin && <FinetuneTab />}
        </ErrorBoundary>
      </div>
    </div>
  );
}
