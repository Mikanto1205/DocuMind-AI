/** Date et heure complètes (au format français), « — » si absente. */
export const fmtTs = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("fr-FR", { dateStyle: "medium", timeStyle: "medium" }) : "—";
