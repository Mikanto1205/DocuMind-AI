import { useAuth } from "@/features/auth/useAuth";
import { EvaluationModule } from "@/features/quality/components/evaluation/EvaluationModule";

/** Onglet « Qualification & Validation » : la carte existante « Évaluations et validation avant adoption »,
 * déplacée telle quelle (mêmes données, mêmes routes, mêmes droits). Elle mesure les configurations sur le jeu
 * de référence ; ses données sont relues à chaque ouverture de l'onglet. */
export function QualificationTab({ manage }: { manage: boolean }) {
  const { user } = useAuth();
  return <EvaluationModule manage={manage} admin={user?.role === "admin"} refreshKey={0} />;
}
