// Présentation des types de documents dans le jeu de référence : icône et couleur du badge.
import {
  ArrowLeftRight,
  File,
  FileSignature,
  FileText,
  Landmark,
  Package,
  Receipt,
  ShoppingCart,
  UserRound,
  type LucideIcon,
} from "lucide-react";

const KNOWN: Record<string, [LucideIcon, string, string]> = {
  facture: [FileText, "text-blue-600", "bg-blue-50 text-blue-700 ring-blue-100"],
  bon_livraison: [Package, "text-emerald-600", "bg-emerald-50 text-emerald-700 ring-emerald-100"],
  bon_commande: [ShoppingCart, "text-indigo-600", "bg-indigo-50 text-indigo-700 ring-indigo-100"],
  contrat: [FileSignature, "text-amber-600", "bg-amber-50 text-amber-700 ring-amber-100"],
  cv: [UserRound, "text-cyan-600", "bg-cyan-50 text-cyan-700 ring-cyan-100"],
  recu: [Receipt, "text-teal-600", "bg-teal-50 text-teal-700 ring-teal-100"],
  releve_bancaire: [Landmark, "text-slate-600", "bg-slate-100 text-slate-700 ring-slate-200"],
};
const TRANSFER: [LucideIcon, string, string] = [
  ArrowLeftRight,
  "text-violet-600",
  "bg-violet-50 text-violet-700 ring-violet-100",
];
const OTHER: [LucideIcon, string, string] = [File, "text-slate-500", "bg-slate-100 text-slate-700 ring-slate-200"];

/** [icône, couleur de l'icône, classes du badge] d'un type ; les types nommés « …virement… » sont des virements. */
export function refTypeStyle(docType: string): [LucideIcon, string, string] {
  return KNOWN[docType] ?? (docType.includes("virement") ? TRANSFER : OTHER);
}

/** Champs montrés en priorité dans l'extrait du panneau détaillé. */
export const MAIN_FIELDS = [
  "numero_facture",
  "numero_livraison",
  "numero_commande",
  "numero",
  "reference",
  "date",
  "date_emission",
  "date_facture",
  "fournisseur",
  "client",
  "beneficiaire",
  "donneur_ordre",
  "montant_ttc",
  "montant",
  "total",
  "nom",
  "prenom",
];

/** Nom affiché d'un document : sans extension (le nom complet reste en infobulle). */
export const displayName = (name: string) => name.replace(/\.[a-z0-9]{2,5}$/i, "");
