/** Pourcentage entier (« 82 % »), « — » si absent. */
export const pct = (x: number | null) => (x == null ? "—" : `${Math.round(x * 100)} %`);
