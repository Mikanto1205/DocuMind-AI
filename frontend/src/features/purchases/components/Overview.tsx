import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeftRight,
  ArrowRight,
  CreditCard,
  ExternalLink,
  FileCheck,
  FileMinus,
  FilePen,
  FileSearch,
  FileSignature,
  FileText,
  PackageCheck,
  PieChart as PieIcon,
  Receipt,
  ShoppingCart,
  TrendingUp,
  Truck,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import {
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Dialog } from "@/shared/components/Dialog";
import { NotesHint } from "@/shared/components/NotesHint";
import { useFetch } from "@/shared/hooks/useFetch";
import StatusBadge from "@/shared/components/StatusBadge";
import type { Overview as OverviewData } from "@/features/purchases/types";
import { COLORS, compact, day, money, monthLabel } from "@/features/purchases/format";
import { Box, Empty, Loading } from "@/features/purchases/components/shared";
import { SpendingView } from "@/features/purchases/components/SpendingView";
import { SuppliersView } from "@/features/purchases/components/SuppliersView";
import { ControlsView } from "@/features/purchases/components/ControlsView";
import { ReconciliationView } from "@/features/purchases/components/ReconciliationView";
import { DocumentsView, PurchaseDocDialog } from "@/features/purchases/components/DocumentsView";

function Kpi({
  icon,
  tone,
  label,
  value,
  help,
}: {
  icon: ReactNode;
  tone: string;
  label: string;
  value: ReactNode;
  help: string;
}) {
  return (
    <div className="card flex min-w-0 items-start gap-3 p-4 fit:p-3">
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`}>{icon}</span>
      <div className="min-w-0">
        <p className="text-sm text-slate-600">{label}</p>
        <p className="truncate text-2xl font-bold tabular-nums text-slate-900">{value}</p>
        <p className="text-xs text-slate-500">{help}</p>
      </div>
    </div>
  );
}

// Icône et couleur de chaque type de document d'achat
const KIND_STYLE: Record<string, { icon: LucideIcon; tone: string }> = {
  facture: { icon: Receipt, tone: "bg-blue-50 text-blue-600" },
  bon_commande: { icon: ShoppingCart, tone: "bg-emerald-50 text-emerald-600" },
  bon_livraison: { icon: Truck, tone: "bg-amber-50 text-amber-600" },
  devis: { icon: FilePen, tone: "bg-violet-50 text-violet-600" },
  avoir: { icon: FileMinus, tone: "bg-rose-50 text-rose-600" },
  paiement: { icon: CreditCard, tone: "bg-cyan-50 text-cyan-600" },
  contrat: { icon: FileSignature, tone: "bg-indigo-50 text-indigo-600" },
  reception: { icon: PackageCheck, tone: "bg-teal-50 text-teal-600" },
  default: { icon: FileCheck, tone: "bg-slate-100 text-slate-600" },
};

const linkBtn = "text-xs font-medium text-blue-700 hover:underline";
type Modal = "spending" | "reconciliation" | "documents" | null;

/** Page unique de l'analyse des achats : six blocs ; les détails s'ouvrent en fenêtre, à la demande. */
export function Dashboard({
  params,
  refresh,
  canWrite,
  documents,
  onDocuments,
}: {
  params: Record<string, unknown>;
  refresh: number;
  canWrite: boolean;
  documents: boolean;
  onDocuments: (open: boolean) => void;
}) {
  const { data, loading, error } = useFetch<OverviewData>("/purchases/overview", params);
  const [modal, setModal] = useState<Modal>(null);
  const [doc, setDoc] = useState<string | null>(null);
  if (error)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
        Analyse des achats indisponible : {error}
      </p>
    );
  if (!data) return loading ? <Loading /> : null;
  const k = data.kpis;
  const cur = data.currency;
  const r = data.reconciliation;
  const notes = [
    ...data.own_hint.map(
      (h) =>
        `« ${h.name} » émet des factures et en reçoit : c'est probablement votre organisation. Ses factures émises ` +
        "sont des ventes, comptées ici comme achats tant que le réglage FINANCE_OWN_NAMES n'est pas renseigné.",
    ),
    ...data.notes,
  ];

  return (
    <div className="space-y-4 fit:flex fit:min-h-0 fit:flex-1 fit:flex-col fit:space-y-3">
      {notes.length > 0 && (
        <div className="-mb-2 flex justify-end fit:-mb-1">
          <NotesHint notes={notes} />
        </div>
      )}
      {/* Bloc 1 — Indicateurs clés */}
      <section aria-label="Indicateurs clés" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi
          icon={<Wallet size={22} />}
          tone="bg-blue-50 text-blue-600"
          label="Montant total des achats"
          value={k.total !== null ? money(k.total, cur) : "Aucun montant"}
          help={`${k.invoices} facture(s) fournisseur, copies écartées`}
        />
        <Kpi
          icon={<ShoppingCart size={22} />}
          tone="bg-emerald-50 text-emerald-600"
          label="Commandes"
          value={k.orders}
          help={k.orders ? "Bons de commande enregistrés" : "Aucun bon de commande importé"}
        />
        <Kpi
          icon={<Truck size={22} />}
          tone="bg-violet-50 text-violet-600"
          label="Fournisseurs actifs"
          value={k.suppliers}
          help="Fournisseurs présents sur la période"
        />
        <Kpi
          icon={<AlertTriangle size={22} />}
          tone="bg-red-50 text-red-600"
          label="Anomalies détectées"
          value={k.anomalies}
          help={`à traiter, dont ${k.high} de gravité élevée`}
        />
      </section>

      {/* Bloc 2 — Analyse des dépenses */}
      {/* Grand écran : deux rangées de cartes à hauteur fixe, chacune avec son propre défilement */}
      <div className="grid gap-4 xl:grid-cols-3 fit:min-h-0 fit:flex-1 fit:grid-cols-12 fit:grid-rows-2 fit:gap-3">
        <Box
          scroll
          icon={<TrendingUp size={18} className="text-blue-600" aria-hidden />}
          title="Évolution mensuelle des achats"
          className="xl:col-span-2 fit:col-span-5"
          action={
            <button type="button" className={linkBtn} onClick={() => setModal("spending")}>
              Analyse détaillée
            </button>
          }
        >
          {data.monthly.length >= 2 ? (
            <div className="mt-2 h-56 fit:h-auto fit:min-h-36 fit:flex-1">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.monthly} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" />
                  <XAxis dataKey="month" tickFormatter={monthLabel} tick={{ fontSize: 11, fill: "#64748b" }} />
                  <YAxis tickFormatter={compact} tick={{ fontSize: 11, fill: "#64748b" }} width={52} />
                  <Tooltip
                    labelFormatter={(v) => monthLabel(String(v))}
                    formatter={(v) => [money(Number(v), cur), "Achats"]}
                  />
                  <Line dataKey="amount" stroke="#2563eb" strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <Empty>Pas assez de mois de factures pour montrer une évolution.</Empty>
          )}
          <p className="mt-1 text-xs text-slate-500">
            Factures fournisseurs par mois, en {cur === "MGA" ? "ariary" : (cur ?? "devise non lue")}.
          </p>
        </Box>
        <Box
          scroll
          className="fit:col-span-3"
          icon={<PieIcon size={18} className="text-blue-600" aria-hidden />}
          title="Dépenses par catégorie"
        >
          {data.categories.length ? (
            <div className="mt-2 flex flex-1 flex-wrap items-center justify-center gap-4">
              <div className="h-36 w-36">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.categories}
                      dataKey="amount"
                      nameKey="label"
                      innerRadius="60%"
                      outerRadius="100%"
                      paddingAngle={2}
                      stroke="none"
                      isAnimationActive={false}
                    >
                      {data.categories.map((c, i) => (
                        <Cell key={c.label} fill={COLORS[i % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(v, n) => [money(Number(v), cur), n]} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <ul className="min-w-[10rem] flex-1 space-y-1.5 text-sm">
                {data.categories.map((c, i) => (
                  <li key={c.label} className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-2">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full"
                        style={{ background: COLORS[i % COLORS.length] }}
                      />
                      <span className="truncate">{c.label}</span>
                    </span>
                    <span className="whitespace-nowrap font-semibold tabular-nums">
                      {c.share.toLocaleString("fr-FR")} %
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <Empty>Aucune facture avec un montant lisible.</Empty>
          )}
        </Box>

        {/* Bloc 3 — Performance des fournisseurs · Bloc 4 — Alertes et anomalies */}
        <SuppliersView params={params} className="xl:col-span-3 fit:col-span-4" />
        <ControlsView refresh={refresh} canWrite={canWrite} className="xl:col-span-3 fit:col-span-5" />

        {/* Activité documentaire récente (le rapprochement s'ouvre depuis l'en-tête de la carte) */}
        <section
          className="card min-w-0 overflow-hidden xl:col-span-3 fit:col-span-7 fit:flex fit:min-h-0 fit:flex-col"
          aria-label="Activité documentaire récente"
        >
          <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4 fit:px-4 fit:py-2.5">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-50 text-blue-600">
                <FileText size={20} aria-hidden />
              </span>
              <div>
                <h3 className="font-semibold text-slate-900">Activité documentaire récente</h3>
                <p className="text-xs text-slate-500">
                  Les {data.latest.length} derniers documents d'achat analysés par DocuMind
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-secondary !px-3 !py-1.5 text-sm"
                onClick={() => setModal("reconciliation")}
              >
                <ArrowLeftRight size={15} aria-hidden />
                Rapprochements
                {r.ecarts + r.incomplets > 0 && (
                  <span className="rounded-full bg-amber-100 px-1.5 text-[11px] font-semibold text-amber-800">
                    {r.ecarts + r.incomplets}
                  </span>
                )}
              </button>
              <button type="button" className="btn-primary !px-3 !py-1.5 text-sm" onClick={() => onDocuments(true)}>
                Tous les documents
                <ArrowRight size={15} aria-hidden />
              </button>
            </div>
          </div>
          {data.latest.length ? (
            <div className="fit-fill card-scroll" tabIndex={0} aria-label="Derniers documents d'achat">
              <table className="w-full table-fixed text-sm">
                <thead className="sticky top-0 z-10 bg-slate-50">
                  <tr>
                    <th className="th !px-5 w-[29%]">Document</th>
                    <th className="th !px-3 w-[18%]">Fournisseur</th>
                    <th className="th !px-3 w-[13%]">Référence</th>
                    <th className="th !px-3 w-[14%] text-right">Montant</th>
                    <th className="th !px-3 w-[11%]">Statut</th>
                    <th className="th !px-3 w-[15%]">Date</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.latest.map((d) => {
                    const kind = KIND_STYLE[d.kind] ?? KIND_STYLE.default;
                    return (
                      <tr key={d.id} className="group transition-colors hover:bg-blue-50/40">
                        <td className="td !px-5 !py-3">
                          <div className="flex min-w-0 items-center gap-3">
                            <span
                              className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${kind.tone}`}
                            >
                              <kind.icon size={17} aria-hidden />
                            </span>
                            <div className="min-w-0">
                              <p className="truncate font-medium text-slate-900">{d.kind_label}</p>
                              <p className="truncate text-xs text-slate-500" title={d.filename}>
                                {d.filename}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="td !px-3 !py-3">
                          <span className="block truncate text-slate-700" title={d.supplier ?? ""}>
                            {d.supplier ?? "Non identifié"}
                          </span>
                        </td>
                        <td className="td !px-3 !py-3">
                          <span className="block truncate font-mono text-xs text-slate-600" title={d.reference ?? ""}>
                            {d.reference ?? "Aucune"}
                          </span>
                        </td>
                        <td className="td !px-3 !py-3 text-right font-semibold tabular-nums text-slate-900">
                          <span className="block truncate">{money(d.amount, d.currency)}</span>
                        </td>
                        <td className="td !px-3 !py-3">
                          <StatusBadge status={d.status} />
                        </td>
                        <td className="td !px-3 !py-3">
                          <div className="flex items-center justify-between gap-2">
                            <span className="whitespace-nowrap text-xs text-slate-600">{day(d.date)}</span>
                            <span className="flex shrink-0 gap-0.5">
                              <button
                                type="button"
                                className="rounded-lg p-1.5 text-slate-500 hover:bg-white hover:text-blue-700"
                                aria-label={`Analyse de ${d.filename}`}
                                title="Résultat de l'analyse"
                                onClick={() => setDoc(d.id)}
                              >
                                <FileSearch size={15} />
                              </button>
                              <Link
                                to={`/documents/${d.id}`}
                                className="rounded-lg p-1.5 text-slate-500 hover:bg-white hover:text-blue-700"
                                aria-label={`Ouvrir la fiche de ${d.filename}`}
                                title="Ouvrir la fiche documentaire"
                              >
                                <ExternalLink size={15} />
                              </Link>
                            </span>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-5">
              <Empty>Aucun document d'achat traité.</Empty>
            </div>
          )}
        </section>
      </div>

      {modal === "spending" && (
        <Dialog title="Analyse détaillée des dépenses" onClose={() => setModal(null)} width="max-w-6xl">
          <SpendingView params={params} />
        </Dialog>
      )}
      {modal === "reconciliation" && (
        <Dialog title="Rapprochement documentaire" onClose={() => setModal(null)} width="max-w-5xl">
          <ReconciliationView refresh={refresh} canWrite={canWrite} />
        </Dialog>
      )}
      {documents && (
        <Dialog title="Documents d'achat analysés" onClose={() => onDocuments(false)} width="max-w-6xl">
          <DocumentsView params={params} />
        </Dialog>
      )}
      {doc && <PurchaseDocDialog id={doc} onClose={() => setDoc(null)} />}
    </div>
  );
}
