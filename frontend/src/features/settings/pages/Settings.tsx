import { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import AuditTab from "@/features/settings/components/AuditTab";
import RulesTab from "@/features/settings/components/RulesTab";
import UsersTab from "@/features/settings/components/UsersTab";
import { NotificationSettings } from "@/features/notifications/components/NotificationSettings";
import { useAuth } from "@/features/auth/useAuth";
import type { Role } from "@/shared/types";

const ALL: { key: string; label: string; roles: Role[] }[] = [
  { key: "users", label: "Utilisateurs & rôles", roles: ["admin"] },
  { key: "rules", label: "Règles métier", roles: ["admin", "superviseur"] },
  { key: "audit", label: "Journal d'audit", roles: ["admin", "auditeur"] },
  {
    key: "notifications",
    label: "Notifications d'événements et d'alertes",
    roles: ["admin", "superviseur", "auditeur"],
  },
];

export default function Settings() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();

  const tabs = ALL.filter((t) => t.roles.includes(user!.role));

  // Initialiser avec le paramètre URL si valide, sinon premier onglet
  const initialTab = searchParams.get("tab");
  const [tab, setTab] = useState(initialTab && tabs.some((t) => t.key === initialTab) ? initialTab : tabs[0]?.key);

  // Synchronisation si l'URL change (ex: clic sur un lien externe)
  useEffect(() => {
    const urlTab = searchParams.get("tab");
    if (urlTab && tabs.some((t) => t.key === urlTab) && urlTab !== tab) {
      setTab(urlTab);
    }
  }, [searchParams, tabs, tab]);

  return (
    <div className="fit-page space-y-5 fit:space-y-3">
      <div className="page-hero fit-compact">
        <h1 className="relative z-10 text-2xl font-bold fit:text-xl">Paramètres</h1>
        <p className="relative z-10 mt-1 text-sm text-blue-100">
          Comptes, règles métier, journal d'audit et notifications.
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
      <div
        key={tab}
        role="tabpanel"
        tabIndex={0}
        className="fit-fill card-scroll animate-fade fit:-mx-1 fit:px-1 fit:pb-1"
      >
        {tab === "users" && <UsersTab />}
        {tab === "rules" && <RulesTab canEdit={user!.role === "admin"} />}
        {tab === "audit" && <AuditTab />}
        {tab === "notifications" && <NotificationSettings />}
      </div>
    </div>
  );
}
