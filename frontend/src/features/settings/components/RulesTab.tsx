import { RulesManager } from "@/features/rules/components/RulesManager";

/** Onglet Paramètres > Règles métier : la gestion complète vit dans la fonctionnalité « rules ». */
export default function RulesTab({ canEdit }: { canEdit: boolean }) {
  return <RulesManager canEdit={canEdit} />;
}
