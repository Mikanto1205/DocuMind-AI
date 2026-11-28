import type { ReactNode } from "react";
import { ArrowDownCircle, ArrowUpCircle, CalendarClock, Landmark, Receipt, TrendingDown } from "lucide-react";
import type { Forecast, ForecastCurrency } from "@/features/finance/types";
import { money } from "@/features/finance/format";

function Tile({
  icon,
  tone,
  label,
  value,
  nature,
  foot,
}: {
  icon: ReactNode;
  tone: string;
  label: string;
  value: string;
  nature: "Confirmé" | "Estimé" | "Confirmé + estimé" | "Inconnu";
  foot?: ReactNode;
}) {
  const natureTone =
    nature === "Confirmé"
      ? "bg-emerald-50 text-emerald-700"
      : nature === "Inconnu"
        ? "bg-slate-100 text-slate-600"
        : "bg-violet-50 text-violet-700";
  return (
    <div className="card flex min-w-0 flex-col gap-1 p-4 fit:p-3">
      <div className="flex items-center justify-between gap-2">
        <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${tone}`}>{icon}</span>
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${natureTone}`}>{nature}</span>
      </div>
      <p className="truncate text-xl font-bold tabular-nums text-slate-900" title={value}>
        {value}
      </p>
      <p className="text-sm text-slate-500">{label}</p>
      {foot && <p className="text-xs text-slate-500">{foot}</p>}
    </div>
  );
}

/** Six indicateurs prévisionnels de la devise choisie ; la nature (confirmé / estimé) est toujours indiquée. */
export function ForecastKpis({
  c,
  treasury,
  months,
}: {
  c: ForecastCurrency;
  treasury: Forecast["treasury"];
  months: number;
}) {
  const k = c.kpis;
  const cur = c.currency;
  const hasEstimates = k.outflow_estimated > 0 || k.inflow_estimated > 0;
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
      <Tile
        icon={<Landmark size={18} />}
        tone="bg-blue-50 text-blue-600"
        label={`Trésorerie prévisionnelle à ${months} mois`}
        value={c.balance_known ? money(c.end_balance, cur) : "Non calculable"}
        nature={!c.balance_known ? "Inconnu" : hasEstimates ? "Confirmé + estimé" : "Confirmé"}
        foot={
          c.balance_known
            ? `Départ : ${money(c.treasury, cur)} (dernier relevé)`
            : treasury
              ? `Solde du relevé dans une autre devise · variation : ${money(c.timeline[c.timeline.length - 1]?.cumulative ?? 0, cur)}`
              : `Aucun relevé bancaire · variation : ${money(c.timeline[c.timeline.length - 1]?.cumulative ?? 0, cur)}`
        }
      />
      <Tile
        icon={<ArrowUpCircle size={18} />}
        tone="bg-emerald-50 text-emerald-600"
        label="Encaissements attendus"
        value={money(k.inflow_confirmed + k.inflow_estimated, cur)}
        nature={k.inflow_estimated > 0 ? "Confirmé + estimé" : "Confirmé"}
        foot={k.inflow_estimated > 0 ? `dont estimé : ${money(k.inflow_estimated, cur)}` : undefined}
      />
      <Tile
        icon={<ArrowDownCircle size={18} />}
        tone="bg-red-50 text-red-600"
        label="Décaissements prévus"
        value={money(k.outflow_confirmed, cur)}
        nature="Confirmé"
        foot={
          k.undated_outflows > 0 ? `+ ${money(k.undated_outflows, cur)} sans échéance` : "Factures et virements connus"
        }
      />
      <Tile
        icon={<TrendingDown size={18} />}
        tone="bg-violet-50 text-violet-600"
        label="Dépenses futures estimées"
        value={
          c.reliability.level === "insuffisante" && k.outflow_estimated === 0
            ? "Non estimable"
            : money(k.outflow_estimated, cur)
        }
        nature="Estimé"
        foot={c.reliability.label}
      />
      <Tile
        icon={<CalendarClock size={18} />}
        tone="bg-amber-50 text-amber-600"
        label="Paiements à effectuer (30 jours)"
        value={money(k.due_soon.amount, cur)}
        nature="Confirmé"
        foot={`${k.due_soon.count} paiement(s), retards compris`}
      />
      <Tile
        icon={<Receipt size={18} />}
        tone="bg-cyan-50 text-cyan-600"
        label="Factures clients attendues"
        value={money(k.receivables.amount, cur)}
        nature="Confirmé"
        foot={`${k.receivables.count} facture(s) non réglée(s)`}
      />
    </div>
  );
}
