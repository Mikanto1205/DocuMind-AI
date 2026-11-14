import { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import AuditTab from "@/features/settings/components/AuditTab";
import RulesTab from "@/features/settings/components/RulesTab";
import SystemTab from "@/features/settings/components/SystemTab";
import UsersTab from "@/features/settings/components/UsersTab";
import { useAuth } from "@/features/auth/useAuth";
import type { Role } from "@/shared/types";

const ALL: { key: string; label: string; roles: Role[] }[] = [
  { key: "users", label: "Utilisateurs & rôles", roles: ["admin"] },
  { key: "rules", label: "Règles métier", roles: ["admin", "superviseur"] },
  { key: "audit", label: "Journal d'audit", roles: ["admin", "auditeur"] },
  { key: "system", label: "OCR & IA", roles: ["admin", "superviseur"] },
];

export default function Settings() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  
  const tabs = ALL.filter((t) => t.roles.includes(user!.role));
  
  // Initialiser avec le paramètre URL si valide, sinon premier onglet
  const initialTab = searchParams.get("tab");
  const [tab, setTab] = useState(
    initialTab && tabs.some((t) => t.key === initialTab) ? initialTab : tabs[0]?.key
  );

  // Synchronisation si l'URL change (ex: clic sur un lien externe)
  useEffect(() => {
    const urlTab = searchParams.get("tab");
    if (urlTab && tabs.some((t) => t.key === urlTab) && urlTab !== tab) {
      setTab(urlTab);
    }
  }, [searchParams, tabs, tab]);

  return (
    <div className="space-y-5">
      <div className="page-hero">
        <h1 className="relative z-10 text-2xl font-bold">Paramètres</h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Comptes, règles métier, audit et état des moteurs OCR / IA.
        </p>
      </div>
      <div className="flex gap-2 overflow-x-auto" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setTab(t.key)}
            className={`chip ${tab === t.key ? "chip-on" : ""}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div key={tab} className="animate-fade">
        {tab === "users" && <UsersTab />}
        {tab === "rules" && <RulesTab canEdit={user!.role === "admin"} />}
        {tab === "audit" && <AuditTab />}
        {tab === "system" && <SystemTab />}
      </div>
    </div>
  );
}