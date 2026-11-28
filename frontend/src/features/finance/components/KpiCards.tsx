import type { ReactNode } from "react";
import { AlertTriangle, ArrowDownRight, ArrowUpRight, CheckCircle2, CircleAlert, FileText, Wallet } from "lucide-react";
import type { FinanceResults } from "@/features/finance/types";
import { money } from "@/features/finance/format";

function Card({
  icon,
  tone,
  value,
  label,
  foot,
  title,
}: {
  icon: ReactNode;
  tone: string;
  value: ReactNode;
  label: string;
  foot?: ReactNode;
  title?: string;
}) {
  return (
    <div className="card flex min-w-0 items-start gap-3 p-4 fit:p-3" title={title}>
      <span className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ${tone}`}>{icon}</span>
      <div className="min-w-0">
        <p className="truncate text-2xl font-bold tabular-nums text-slate-900">{value}</p>
        <p className="text-sm text-slate-500">{label}</p>
        {foot && <div className="mt-1 text-xs">{foot}</div>}
      </div>
    </div>
  );
}

const pct = (n: number, total: number) => (total ? `${Math.round((100 * n) / total)} %` : "—");

/** Cinq indicateurs calculés par le serveur sur les documents réels de la période. */
export function KpiCards({ data, loading }: { data: FinanceResults | null; loading: boolean }) {
  if (loading)
    return (
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" aria-busy="true">
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="shimmer h-24 rounded-xl" />
        ))}
      </div>
    );
  if (!data) return null;
  const k = data.kpis;
  const trend =
    k.previous !== null && k.previous > 0 ? Math.round(((k.analyzed - k.previous) / k.previous) * 100) : null;
  const main = data.amounts[0];
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      <Card
        icon={<FileText size={22} />}
        tone="bg-blue-50 text-blue-600"
        value={k.analyzed}
        label="Documents financiers analysés"
        foot={
          trend !== null ? (
            <span
              className={`inline-flex items-center gap-0.5 font-semibold ${trend >= 0 ? "text-emerald-700" : "text-red-700"}`}
            >
              {trend >= 0 ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}
              {trend > 0 ? "+" : ""}
              {trend} % vs période précédente
            </span>
          ) : (
            <span className="text-slate-500">{k.validated} validé(s) par un humain</span>
          )
        }
      />
      <Card
        icon={<Wallet size={22} />}
        tone="bg-indigo-50 text-indigo-600"
        value={main ? money(main.facture || main.paiement || main.depense, main.currency, true) : "—"}
        label={
          main
            ? (main.facture ? "Factures" : main.paiement ? "Paiements" : "Dépenses") + " identifiées"
            : "Montant identifié"
        }
        title="Montants lus dans les documents, par devise et par nature (jamais additionnés entre eux) ; doublons écartés"
        foot={
          main ? (
            <ul className="space-y-0.5 text-slate-500">
              {data.amounts.slice(0, 2).map((a) => (
                <li key={a.currency} className="truncate">
                  {a.facture > 0 && `Fact. ${money(a.facture, a.currency, true)}`}
                  {a.paiement > 0 && `${a.facture > 0 ? " · " : ""}Paie. ${money(a.paiement, a.currency, true)}`}
                  {a.depense > 0 && ` · Dép. ${money(a.depense, a.currency, true)}`}
                  {a.currency === "devise non précisée" && " (devise non lue)"}
                </li>
              ))}
              {data.amounts.length > 2 && <li>+ {data.amounts.length - 2} autre(s) devise(s)</li>}
            </ul>
          ) : (
            <span className="text-slate-500">Aucun montant lisible</span>
          )
        }
      />
      <Card
        icon={<CheckCircle2 size={22} />}
        tone="bg-emerald-50 text-emerald-600"
        value={k.conformes}
        label="Conformes"
        foot={<span className="font-semibold text-emerald-700">{pct(k.conformes, k.analyzed)}</span>}
        title="Validés par un humain, montant lisible, aucune anomalie ouverte"
      />
      <Card
        icon={<AlertTriangle size={22} />}
        tone="bg-amber-50 text-amber-600"
        value={k.a_verifier}
        label="À vérifier"
        foot={<span className="font-semibold text-amber-700">{pct(k.a_verifier, k.analyzed)}</span>}
        title="Sans anomalie ouverte mais pas encore validés, montant illisible ou dossier escaladé"
      />
      <Card
        icon={<CircleAlert size={22} />}
        tone="bg-red-50 text-red-600"
        value={k.anomalies}
        label="Avec anomalies"
        foot={<span className="font-semibold text-red-700">{pct(k.anomalies, k.analyzed)}</span>}
        title="Au moins une anomalie ouverte (doublon, calcul, montant, date, fraude…)"
      />
    </div>
  );
}
