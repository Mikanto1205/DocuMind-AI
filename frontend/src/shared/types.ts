/** Identifiant public (UUID) renvoyé par l'API ; le journal d'audit seul garde des numéros (données signées). */
export type Uuid = string;

export type Role = "operateur" | "superviseur" | "admin" | "auditeur";
