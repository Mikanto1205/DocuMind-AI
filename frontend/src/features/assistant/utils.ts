import type { ChatData, ConversationDetail } from "@/features/assistant/types";

/** Origine de la réponse, en langage métier (aucun nom de fournisseur ou de modèle d'IA). */
export const answerOrigin = (d: ChatData) =>
  d.engine.startsWith("groq")
    ? "Rédigée par l'IA à partir de vos documents"
    : d.engine.startsWith("calcul")
      ? "Calculée par DocuMind sur vos données (sans IA)"
      : d.engine.startsWith("données")
        ? "Lue dans les données extraites (sans IA)"
        : "Résultat de la recherche dans vos documents (sans IA)";

const DAY = 86_400_000;

/** Date d'activité courte : heure aujourd'hui, « Hier », jour de la semaine, puis date. */
export function activityLabel(iso: string) {
  const d = new Date(iso);
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  if (d >= start) return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  if (d.getTime() >= start.getTime() - DAY) return "Hier";
  if (d.getTime() >= start.getTime() - 6 * DAY) return d.toLocaleDateString("fr-FR", { weekday: "long" });
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}

export const fullDate = (iso: string) =>
  new Date(iso).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" });

/** Contenu d'une conversation en texte brut, pour le presse-papiers. */
export function conversationText(c: ConversationDetail) {
  const lines = [c.title, `Dernière activité : ${fullDate(c.updated_at)}`, ""];
  if (c.documents.length) lines.push("Documents associés :", ...c.documents.map((d) => `- ${d.filename}`), "");
  for (const m of c.messages) {
    lines.push(
      `${m.role === "user" ? "Vous" : "Assistant DocuMind AI"}${m.created_at ? ` (${fullDate(m.created_at)})` : ""} :`,
    );
    lines.push(m.text, "");
  }
  return lines.join("\n");
}

/** Copie dans le presse-papiers ; false si le navigateur la refuse (contexte non sécurisé). */
export async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

export const MIME_LABELS: Record<string, string> = {
  "application/pdf": "PDF",
  "image/png": "PNG",
  "image/jpeg": "JPEG",
  "image/tiff": "TIFF",
  "image/webp": "WEBP",
};
