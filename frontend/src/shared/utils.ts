export const STATUS_LABELS: Record<string, string> = {
  uploaded: "En file",
  processing: "En cours",
  a_valider: "À valider",
  valide: "Validé",
  integre: "Intégré",
  rejete: "Rejeté",
  erreur: "Erreur",
};
export const TYPE_LABELS: Record<string, string> = {
  facture: "Facture",
  contrat: "Contrat",
  cv: "CV",
  bon_commande: "Bon de commande",
  bon_livraison: "Bon de livraison",
  recu: "Reçu",
  releve_bancaire: "Relevé bancaire",
  formulaire: "Formulaire",
  autre: "Autre",
  inconnu: "Inconnu",
};
export const ROLE_LABELS: Record<string, string> = {
  operateur: "Opérateur",
  superviseur: "Superviseur",
  admin: "Administrateur",
  auditeur: "Auditeur",
};
/** Actions de l'historique d'un document (ValidationEvent.action). */
export const EVENT_LABELS: Record<string, string> = {
  extraction: "Extraction OCR + IA",
  correction: "Correction de champs",
  validation: "Validation",
  rejet: "Rejet",
  retraitement: "Retraitement",
  integration: "Envoi vers un système externe",
  commentaire: "Commentaire",
  assignation: "Assignation",
  escalade: "Escalade",
  fin_escalade: "Escalade levée",
  anomalie_resolue: "Anomalie résolue",
  anomalie_rouverte: "Anomalie rouverte",
};

export const KIND_LABELS: Record<string, string> = {
  doublon: "Doublon",
  montant_anormal: "Montant anormal",
  incoherence: "Incohérence",
  champ_manquant: "Champ manquant",
  fraude: "Risque de fraude",
  reconciliation: "Rapprochement",
  document_incomplet: "Document non rempli",
  extraction_vide: "Aucune donnée extraite",
};
export const REASON_LABELS: Record<string, string> = {
  erreur: "Erreur de traitement",
  escalade: "Escaladé",
  anomalie: "Anomalie critique",
  fraude: "Risque de fraude",
  confiance: "Confiance faible",
};
export const SOURCE_LABELS: Record<string, string> = {
  upload: "Import web",
  dossier: "Dossier surveillé",
  email: "E-mail",
};

const FIELD_LABELS: Record<string, string> = {
  fournisseur: "Fournisseur",
  numero_facture: "N° de facture",
  date_emission: "Date d'émission",
  echeance: "Échéance",
  montant_ht: "Montant HT",
  tva: "TVA",
  montant_ttc: "Montant TTC",
  devise: "Devise",
  numero_commande: "N° de commande",
  numero_livraison: "N° de livraison",
  iban: "IBAN",
  date: "Date",
  quantite: "Quantité",
  prix_unitaire: "Prix unitaire",
  parties: "Parties",
  objet: "Objet",
  date_debut: "Date de début",
  date_fin: "Date de fin",
  montant: "Montant",
  nom: "Nom",
  email: "E-mail",
  telephone: "Téléphone",
  competences: "Compétences",
  commercant: "Commerçant",
  // ▼▼▼ AJOUTS POUR LES CV ▼▼▼
  formation: "Formation",
  experience: "Expérience",
  // ▲▲▲ FIN AJOUTS ▲▲▲
  banque: "Banque",
  titulaire: "Titulaire",
  solde_initial: "Solde initial",
  solde_final: "Solde final",
  total_debits: "Total des débits",
  total_credits: "Total des crédits",
  intitule: "Intitulé",
  numero_dossier: "N° de dossier",
  titre: "Titre",
  source: "Source",
  auteur: "Auteur",
  sujet: "Sujet",
  resume: "Résumé",
};
export const humanize = (k: string) => FIELD_LABELS[k] ?? k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/** Libellé d'un type : type connu, sinon intitulé reconnu par l'IA (« Autorisation d'ordre de virement »), sinon nom lisible. */
export const typeLabel = (t: string, label?: string | null) =>
  TYPE_LABELS[t] ?? label ?? t.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

export const fmtDate = (s?: string | null) =>
  s ? new Date(s).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "short" }) : "—";

export const fmtSize = (n: number) =>
  n < 1024 ? `${n} o` : n < 1048576 ? `${(n / 1024).toFixed(0)} Ko` : `${(n / 1048576).toFixed(1)} Mo`;

export const fmtNum = (n: number | null | undefined) =>
  n === null || n === undefined ? "—" : n.toLocaleString("fr-FR");

/** Premières lignes d'un tableau ; `rows` null = toutes. */
export const limitRows = <T>(items: T[], rows: number | null): T[] => (rows === null ? items : items.slice(0, rows));

/** Date AAAA-MM-JJ d'il y a `days` jours, à l'heure locale. */
export function daysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** Lit un montant écrit « 1 344 000,50 », « 1.344.000,50 » ou « 1,344,000.50 » (même logique que le backend). */
export function parseAmount(v?: string | null): number | null {
  if (!v) return null;
  let s = v.replace(/[^\d,.-]/g, "");
  if (!/\d/.test(s)) return null;
  if (s.includes(",") && s.includes(".")) {
    s = s.lastIndexOf(",") > s.lastIndexOf(".") ? s.replace(/\./g, "").replace(",", ".") : s.replace(/,/g, "");
  } else if (s.includes(",")) {
    const tail = s.split(",").pop() ?? "";
    s = tail.length <= 2 ? s.replace(",", ".") : s.replace(/,/g, "");
  } else if ((s.match(/\./g) ?? []).length > 1 || (s.includes(".") && (s.split(".").pop() ?? "").length === 3)) {
    s = s.replace(/\./g, "");
  }
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

/** Taille réelle du fichier déposé (octets enregistrés à l'import), en Ko ou Mo ; « Non disponible » sinon. */
export function fileSizeLabel(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes) || bytes <= 0) return "Non disponible";
  const fmt = (n: number, digits: number) => n.toLocaleString("fr-FR", { maximumFractionDigits: digits });
  if (bytes < 1024 * 1024) {
    const ko = bytes / 1024;
    return `${fmt(ko, ko < 10 ? 1 : 0)} Ko`;
  }
  const mo = bytes / (1024 * 1024);
  return `${fmt(mo, mo < 10 ? 2 : 1)} Mo`;
}

const MIME_FORMATS: Record<string, string> = {
  "application/pdf": "PDF",
  "image/png": "PNG",
  "image/jpeg": "JPG",
  "image/tiff": "TIFF",
  "image/webp": "WEBP",
};

/** Format du fichier d'après son extension réelle (JPEG affiché JPG), sinon son type MIME ; « Non disponible » sinon. */
export function fileFormat(filename: string | null | undefined, mime?: string | null): string {
  const ext = /\.([a-z0-9]{2,5})$/i.exec(filename ?? "")?.[1]?.toUpperCase();
  if (ext) return ext === "JPEG" ? "JPG" : ext === "TIF" ? "TIFF" : ext;
  return (mime && MIME_FORMATS[mime]) || "Non disponible";
}
