import { Link } from "react-router-dom";
import { useFetch } from "@/shared/hooks/useFetch";
import type { BankMatching as Data, BankRow } from "@/features/bank/types";
import { fmtNum } from "@/shared/utils";

const Row = ({ r, tag }: { r: BankRow; tag?: string }) => (
  <li className="flex flex-wrap items-center justify-between gap-2">
    <Link to={`/documents/${r.id}`} className="min-w-0 truncate text-blue-700 hover:underline" dir="auto">
      {r.numero_facture ?? r.filename}
      {r.fournisseur ? ` · ${r.fournisseur}` : ""}
    </Link>
    <span className="text-xs text-slate-500">
      {fmtNum(r.montant_ttc)}
      {tag ? ` · ${tag}` : ""}
    </span>
  </li>
);

export default function BankMatching({ id }: { id: string }) {
  const { data, loading, error } = useFetch<Data>(`/bank/${id}/matching`);
  if (loading && !data) return <div className="shimmer h-16 rounded-lg" />;
  if (error || !data) return <p className="text-sm text-red-600">{error ?? "Pointage indisponible"}</p>;
  return (
    <div className="space-y-3 rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm">
      <p className="font-medium text-blue-900">
        Pointage avec les factures validées ({data.checked} examinées
        {data.period.start && data.period.end ? ` · période ${data.period.start} → ${data.period.end}` : ""})
      </p>
      <div>
        <p className="mb-1 text-xs font-semibold text-emerald-700">Retrouvées sur le relevé ({data.matched.length})</p>
        <ul className="space-y-1">
          {data.matched.length === 0 && <li className="text-xs text-slate-500">Aucune.</li>}
          {data.matched.map((r) => (
            <Row key={r.id} r={r} tag={r.by === "numero" ? "par numéro" : "par montant, à confirmer"} />
          ))}
        </ul>
      </div>
      <div>
        <p className="mb-1 text-xs font-semibold text-amber-700">
          Échues pendant la période mais introuvables ({data.missing.length})
        </p>
        <ul className="space-y-1">
          {data.missing.length === 0 && <li className="text-xs text-slate-500">Aucune.</li>}
          {data.missing.map((r) => (
            <Row key={r.id} r={r} tag={r.echeance ? `échéance ${r.echeance}` : undefined} />
          ))}
        </ul>
      </div>
      <p className="text-xs text-slate-500">{data.note}</p>
    </div>
  );
}
