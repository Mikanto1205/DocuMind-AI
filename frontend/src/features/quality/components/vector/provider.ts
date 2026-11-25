/** Libellé du fournisseur suivi de son hébergement (sans doublon si le libellé le précise déjà). */
export const providerText = (c: { provider_label: string; local: boolean }) => {
  const where = c.local ? "local" : "externe";
  return c.provider_label.toLowerCase().includes(where) ? c.provider_label : `${c.provider_label} · ${where}`;
};
