import { ReferenceSet } from "@/features/quality/components/ReferenceSet";

/** Onglet « Jeu de référence » : la vérité terrain (documents validés et valeurs attendues). L'évaluation des
 * configurations et la décision d'adoption sont dans l'onglet « Qualification & Validation ». */
export function ReferenceTab({ manage }: { manage: boolean }) {
  // Les évaluations se rechargent à l'ouverture de leur onglet : aucun rafraîchissement croisé à transmettre
  return <ReferenceSet manage={manage} onChange={async () => {}} />;
}
