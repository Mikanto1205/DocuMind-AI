import {
  BadgeCheck,
  Bell,
  Coins,
  FileSignature,
  FileText,
  Plug,
  ShoppingCart,
  Truck,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { Category, EventFamily, Priority } from "@/features/notifications/types";

/** Niveaux de priorité : libellé, pastille (texte lisible sans couleur) et barre latérale. */
export const PRIORITY: Record<Priority, { label: string; badge: string; bar: string }> = {
  info: { label: "Information", badge: "bg-slate-100 text-slate-700 ring-slate-200", bar: "bg-slate-300" },
  faible: { label: "Faible", badge: "bg-emerald-50 text-emerald-700 ring-emerald-200", bar: "bg-emerald-400" },
  moyenne: { label: "Moyenne", badge: "bg-amber-50 text-amber-800 ring-amber-200", bar: "bg-amber-400" },
  elevee: { label: "Élevée", badge: "bg-orange-50 text-orange-800 ring-orange-200", bar: "bg-orange-500" },
  critique: { label: "Critique", badge: "bg-red-600 text-white ring-red-600", bar: "bg-red-600" },
};
export const PRIORITIES = Object.keys(PRIORITY) as Priority[];

export const CATEGORY: Record<Category, { label: string; icon: LucideIcon; tone: string }> = {
  finance: { label: "Finance et trésorerie", icon: Coins, tone: "bg-blue-50 text-blue-600" },
  documents: { label: "Documents", icon: FileText, tone: "bg-slate-100 text-slate-600" },
  contrats: { label: "Contrats", icon: FileSignature, tone: "bg-indigo-50 text-indigo-600" },
  rh: { label: "Ressources humaines", icon: Users, tone: "bg-violet-50 text-violet-600" },
  achats: { label: "Achats", icon: ShoppingCart, tone: "bg-emerald-50 text-emerald-600" },
  livraisons: { label: "Livraisons", icon: Truck, tone: "bg-amber-50 text-amber-600" },
  qualite: { label: "Qualité et conformité", icon: BadgeCheck, tone: "bg-teal-50 text-teal-600" },
  integrations: { label: "Intégrations", icon: Plug, tone: "bg-cyan-50 text-cyan-600" },
};
export const categoryStyle = (c: Category | null) =>
  (c && CATEGORY[c]) || { label: "Général", icon: Bell, tone: "bg-slate-100 text-slate-600" };

export const EVENTS: [EventFamily, string, string][] = [
  ["enregistrement", "Enregistrement", "Mapping, connexion, préférences, corrections enregistrés"],
  ["modification", "Modification", "Rôle, statut ou réglage modifié"],
  ["suppression", "Suppression", "Document ou élément supprimé, compte anonymisé"],
  ["activation", "Activation et désactivation", "Intégration ou envoi automatique activé ou désactivé"],
  ["import_export", "Importation et exportation", "Envoi vers un système, export de données"],
  ["echec", "Échec d'une opération", "Toujours affiché : une erreur n'est jamais passée sous silence"],
];

/** « 27/11/2026 à 09:42 » ; « aujourd'hui à 09:42 » pour le jour même. */
export function when(iso: string | null): string {
  if (!iso) return "Date inconnue";
  const d = new Date(iso);
  const time = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const today = new Date();
  if (d.toDateString() === today.toDateString()) return `aujourd'hui à ${time}`;
  return `${d.toLocaleDateString("fr-FR")} à ${time}`;
}
