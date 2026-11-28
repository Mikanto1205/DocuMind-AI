import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  BadgeCheck,
  BarChart3,
  BriefcaseBusiness,
  Bot,
  Braces,
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanText,
  Settings,
  ShieldAlert,
  UploadCloud,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { api } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";
import { NotificationBell } from "@/features/notifications/components/NotificationBell";
import type { NotificationPrefs } from "@/features/notifications/types";
import type { Role } from "@/shared/types";
import { ROLE_LABELS } from "@/shared/utils";

const W: Role[] = ["operateur", "superviseur", "admin"];
const S: Role[] = ["admin", "superviseur", "auditeur"];
const NAV: { to: string; label: string; icon: LucideIcon; roles?: Role[]; end?: boolean; badge?: boolean }[] = [
  { to: "/", label: "Tableau de bord", icon: LayoutDashboard, end: true },
  { to: "/upload", label: "Nouveau traitement", icon: UploadCloud, roles: W },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/validation", label: "Validation", icon: ClipboardCheck, roles: W },
  { to: "/exceptions", label: "Exceptions", icon: ShieldAlert, roles: W, badge: true },
  { to: "/analyses", label: "Analyses spécialisées", icon: BriefcaseBusiness, roles: S },
  { to: "/anomalies", label: "Anomalies", icon: AlertTriangle },
  { to: "/integrations", label: "Données & intégrations", icon: Braces },
  { to: "/insights", label: "Analytique", icon: BarChart3, roles: S },
  { to: "/quality", label: "Qualité & conformité", icon: BadgeCheck, roles: S },
  { to: "/assistant", label: "Assistant IA", icon: Bot },
  { to: "/settings", label: "Paramètres", icon: Settings, roles: S },
];

export default function AppLayout() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const [excCount, setExcCount] = useState(0);
  const nav = useNavigate();
  const loc = useLocation();
  const role = user?.role;

  // Titre de l'onglet propre à chaque page (WCAG 2.4.2) : « Documents · DocuMind AI »
  useEffect(() => {
    const page = [...NAV]
      .sort((a, b) => b.to.length - a.to.length)
      .find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)));
    const detail = /^\/documents\/[^/]+/.test(loc.pathname) ? "Détail du document" : null;
    document.title = `${detail ?? page?.label ?? "Tableau de bord"} · DocuMind AI`;
  }, [loc.pathname]);

  // Préférences des messages de confirmation (familles d'événements, durée) chargées à la connexion
  const toast = useToast();
  useEffect(() => {
    if (!role) return;
    api
      .get<NotificationPrefs>("/notifications/preferences")
      .then((r) => toast.setPrefs({ events: r.data.events, duration: r.data.toast_duration }))
      .catch(() => {});
  }, [role, toast]);

  useEffect(() => {
    if (!role || !W.includes(role)) return;
    const load = () =>
      api
        .get<{ total: number }>("/exceptions/summary")
        .then((r) => setExcCount(r.data.total))
        .catch(() => {});
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, [role, loc.pathname]);

  if (!user) return null;
  const initials = user.full_name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();

  return (
    <div className="min-h-screen lg:flex">
      <a href="#contenu" className="skip-link">
        Aller au contenu
      </a>
      <div
        className={`fixed inset-0 z-30 bg-black/50 backdrop-blur-sm transition-opacity duration-300 lg:hidden ${
          open ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
        onClick={() => setOpen(false)}
      />

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-navy-900 text-slate-300 transition-transform duration-300 ease-out lg:sticky lg:top-0 lg:h-screen lg:shrink-0 lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-5 py-5">
          <div className="flex items-center gap-2 text-white">
            <ScanText className="text-blue-400" size={26} />
            <span className="text-lg font-bold leading-tight">DocuMind AI</span>
          </div>
          <div className="flex items-center gap-1">
            <span className="hidden lg:inline-flex">
              <NotificationBell />
            </span>
            <button
              className="rounded-lg p-2 hover:bg-white/10 lg:hidden"
              onClick={() => setOpen(false)}
              aria-label="Fermer le menu"
            >
              <X size={20} />
            </button>
          </div>
        </div>

        <nav className="stagger flex-1 space-y-1 overflow-y-auto px-3" aria-label="Navigation principale">
          {NAV.filter((n) => !n.roles || n.roles.includes(user.role)).map(({ to, label, icon: Icon, end, badge }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-all duration-200 ${
                  isActive
                    ? "bg-blue-600 text-white shadow-lg shadow-blue-900/40"
                    : "hover:translate-x-1 hover:bg-white/10 hover:text-white"
                }`
              }
            >
              <Icon size={18} className="transition-transform duration-200 group-hover:scale-110" />
              <span className="flex-1">{label}</span>
              {badge && excCount > 0 && (
                <span
                  className="animate-pop rounded-full bg-red-600 px-2 py-0.5 text-[11px] font-bold text-white"
                  aria-label={`${excCount} exceptions`}
                >
                  {excCount}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-white/10 p-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-blue-600 text-sm font-bold text-white">
              {initials}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-white">{user.full_name}</p>
              <p className="text-xs text-slate-400">{ROLE_LABELS[user.role]}</p>
            </div>
            <button
              onClick={() => {
                logout();
                nav("/login");
              }}
              title="Se déconnecter"
              aria-label="Se déconnecter"
              className="rounded-lg p-2 transition hover:bg-white/10"
            >
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-slate-200 bg-white/80 px-4 py-3 backdrop-blur lg:hidden">
          <button
            onClick={() => setOpen(true)}
            aria-label="Ouvrir le menu"
            className="-ml-2 rounded-lg p-2 hover:bg-slate-100"
          >
            <Menu size={22} />
          </button>
          <span className="font-bold text-slate-900">DocuMind AI</span>
          <span className="ml-auto">
            <NotificationBell tone="light" />
          </span>
          {excCount > 0 && (
            <span
              className="rounded-full bg-red-600 px-2 py-0.5 text-xs font-bold text-white"
              aria-label={`${excCount} exceptions`}
            >
              {excCount}
            </span>
          )}
        </header>
        <main id="contenu" className="min-w-0 flex-1 p-4 sm:p-6">
          <div key={loc.pathname} className="page">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
