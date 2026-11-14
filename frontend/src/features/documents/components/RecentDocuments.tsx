import { Link } from "react-router-dom";
import { FileText } from "lucide-react";
import { useFetch } from "@/shared/hooks/useFetch";
import type { DocumentItem } from "@/features/documents/types";
import { fmtDate, fmtSize, typeLabel } from "@/shared/utils";
import StatusBadge from "@/shared/components/StatusBadge";

export default function RecentDocuments() {
  const { data, loading } = useFetch<DocumentItem[]>("/documents", { limit: 5 }, (d) =>
    d.some((x) => x.status === "uploaded" || x.status === "processing"),
  );
  return (
    <div className="card">
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
        <h3 className="font-semibold text-slate-900">Documents récents</h3>
        <Link to="/documents" className="text-sm text-blue-600 hover:underline">
          Tout voir
        </Link>
      </div>
      {loading && <p className="p-5 text-sm text-slate-500">Chargement…</p>}
      {data?.length === 0 && <p className="p-5 text-sm text-slate-500">Aucun document pour l'instant.</p>}
      <ul className="divide-y divide-slate-100">
        {data?.map((d) => (
          <li key={d.id}>
            <Link to={`/documents/${d.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-slate-50">
              <FileText className="shrink-0 text-red-500" size={20} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-slate-900" dir="auto">
                  {d.filename}
                </p>
                <p className="text-xs text-slate-500">
                  {typeLabel(d.doc_type, d.doc_type_label)} • {fmtSize(d.size_bytes)} • {fmtDate(d.created_at)}
                </p>
              </div>
              <StatusBadge status={d.status} />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
