import type { Uuid } from "@/shared/types";

export interface BankRow {
  id: Uuid;
  filename: string;
  fournisseur: string | null;
  numero_facture: string | null;
  montant_ttc: number | null;
  echeance: string | null;
}

export interface BankMatching {
  period: { start: string | null; end: string | null };
  matched: (BankRow & { by: "numero" | "montant" })[];
  missing: BankRow[];
  checked: number;
  note: string;
}
