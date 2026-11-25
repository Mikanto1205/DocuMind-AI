import { useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, FileText, Search } from "lucide-react";
import ConfidenceBadge from "@/shared/components/ConfidenceBadge";
import RiskBadge from "@/shared/components/RiskBadge";
import StatusBadge from "@/shared/components/StatusBadge";
import { useDocTypes } from "@/features/documents/hooks/useDocTypes";
import { useFetch } from "@/shared/hooks/useFetch";
import type { DocumentItem } from "@/features/documents/types";
import { daysAgo, fileFormat, fileSizeLabel, fmtDate, STATUS_LABELS, typeLabel } from "@/shared/utils";
import { TableLimits } from "@/shared/components/TableLimits";

const API_MAX = 500;

// Anomalies ouvertes
function AnomalyCount({ doc, long = false }: { doc: DocumentItem; long?: boolean }) {
  if (["uploaded", "processing", "erreur"].includes(doc.status)) {
    return (
      <span className="text-slate-400" title="Contrôles pas encore effectués">
        —
      </span>
    );
  }

  if (doc.anomaly_count === 0) {
    return (
      <span
        className="inline-flex items-center gap-1 text-emerald-600"
        title="Contrôles effectués : aucune anomalie détectée"
      >
        <CheckCircle2 size={14} />
        Aucune
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1 text-red-600" title={`${doc.anomaly_count} anomalie(s) ouverte(s)`}>
      <AlertTriangle size={14} />
      {doc.anomaly_count}
      {long && " anomalie(s)"}
    </span>
  );
}

/** Format du fichier : pastille sobre, lisible (texte, pas seulement couleur). */
function FormatBadge({ format }: { format: string }) {
  if (format === "Non disponible") return <span className="text-xs text-slate-500">Non disponible</span>;
  return (
    <span className="inline-block rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
      {format}
    </span>
  );
}

export default function Documents({ queue = false }: { queue?: boolean }) {
  // --- LECTURE DES PARAMÈTRES D'URL ---
  const [searchParams] = useSearchParams();
  const initialDocType = searchParams.get("doc_type") || "";
  const initialStatus = searchParams.get("status") || "";

  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(queue ? "a_valider" : initialStatus);
  const [docType, setDocType] = useState(initialDocType);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [days, setDays] = useState<number | null>(null);

  // Synchronisation avec l'URL : seulement quand l'URL change, pas quand l'utilisateur change un filtre
  useEffect(() => {
    setDocType(initialDocType);
    setPage(1);
  }, [initialDocType]);
  useEffect(() => {
    if (queue) return;
    setStatus(initialStatus);
    setPage(1);
  }, [initialStatus, queue]);

  const types = useDocTypes();

  const params = {
    search: search || undefined,
    status: queue ? "a_valider" : status || undefined,
    doc_type: docType || undefined,
    date_from: dateFrom || (days !== null ? daysAgo(days) : undefined),
    date_to: dateTo || undefined,
    limit: API_MAX,
  };

  const { data, loading, error } = useFetch<DocumentItem[]>("/documents", params, (d) =>
    d.some((x) => x.status === "uploaded" || x.status === "processing"),
  );

  const totalPages = Math.ceil((data?.length ?? 0) / 10);
  const startIndex = (page - 1) * 10;
  const visible = (data ?? []).slice(startIndex, startIndex + 10);

  return (
    <div className="w-full min-w-0 space-y-5">
      {/* En-tête */}
      <div className="page-hero">
        <h1 className="relative z-10 text-2xl font-bold">
          {queue ? "Validation des données" : "Documents & historique"}
        </h1>

        <p className="relative z-10 mt-1 text-sm text-blue-100">
          {queue
            ? "Vérifiez et corrigez les données extraites avant l'intégration."
            : "Recherche par nom, type, fournisseur, numéro, contenu ou date."}
        </p>
      </div>

      {/* Barre des filtres */}
      <div
        className={`card grid min-w-0 items-center gap-3 p-4 sm:grid-cols-2 ${
          queue ? "lg:grid-cols-5" : "lg:grid-cols-6"
        }`}
      >
        {/* Recherche */}
        <div className="relative min-w-0 sm:col-span-2">
          <Search size={18} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            className="input w-full min-w-0 pl-10"
            placeholder="Rechercher (fournisseur, n° de facture, texte…)"
            aria-label="Rechercher un document"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {/* Statuts */}
        {!queue && (
          <select
            className="input w-full min-w-0"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Filtrer par statut"
          >
            <option value="">Tous les statuts</option>
            {Object.entries(STATUS_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        )}

        {/* Types */}
        <select
          className="input w-full min-w-0"
          value={docType}
          onChange={(e) => setDocType(e.target.value)}
          aria-label="Filtrer par type de document"
        >
          <option value="">Tous les types</option>
          {types.map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>

        {/* Dates */}
        <div className="grid min-w-0 grid-cols-2 gap-2 sm:col-span-2">
          <input
            type="date"
            className="input w-full min-w-0"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="Du"
          />
          <input
            type="date"
            className="input w-full min-w-0"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="Au"
          />
        </div>
      </div>

      {/* Limites et période */}
      <TableLimits
        rows={null}
        onRows={() => {}}
        shown={visible.length}
        total={data?.length}
        capped={data?.length === API_MAX}
        days={days}
        onDays={(newDays) => {
          setDays(newDays);
          setPage(1);
        }}
      />

      {/* Chargement et erreurs */}
      {loading && !data && <p className="text-slate-500">Chargement…</p>}
      {error && <p className="text-red-600">{error}</p>}
      {data?.length === 0 && <p className="card p-6 text-center text-sm text-slate-500">Aucun document trouvé.</p>}

      {/* Tableau desktop */}
      {!!data?.length && (
        <div className="card min-w-0 overflow-x-auto hidden md:block">
          <table className="w-full">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th">Fichier</th>
                <th
                  className="th whitespace-nowrap"
                  title="Format réel du fichier déposé (extension vérifiée à l'import)"
                >
                  Format
                </th>
                <th className="th whitespace-nowrap text-right" title="Taille réelle du fichier original déposé">
                  Taille
                </th>
                <th className="th">Type</th>
                <th className="th">Statut</th>
                <th
                  className="th"
                  title="Les informations ont-elles été bien lues ? (OCR + IA). Le risque de fraude est indiqué à part."
                >
                  Confiance lecture
                </th>
                <th className="th">Anomalies</th>
                <th className="th">Importé</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50">
                  <td className="td">
                    <Link
                      to={`/documents/${d.id}`}
                      className="flex items-center gap-2 font-medium text-slate-900 hover:text-blue-600"
                    >
                      <FileText size={16} className="shrink-0 text-red-500" />
                      <span className="max-w-[260px] truncate" dir="auto">
                        {d.filename}
                      </span>
                    </Link>
                  </td>
                  <td className="td">
                    <FormatBadge format={fileFormat(d.filename, d.mime_type)} />
                  </td>
                  <td
                    className="td whitespace-nowrap text-right tabular-nums text-slate-700"
                    title={d.size_bytes ? `${d.size_bytes.toLocaleString("fr-FR")} octets` : undefined}
                  >
                    {fileSizeLabel(d.size_bytes)}
                  </td>
                  <td className="td">{typeLabel(d.doc_type, d.doc_type_label)}</td>
                  <td className="td">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge status={d.status} />
                      {d.escalated && (
                        <span className="rounded-full bg-fuchsia-100 px-2 py-0.5 text-xs font-medium text-fuchsia-700 ring-1 ring-fuchsia-200">
                          Escaladé
                        </span>
                      )}
                      <RiskBadge score={d.fraud_score} />
                    </div>
                    {d.status === "erreur" && d.error_message && (
                      <p className="mt-1 max-w-xs text-xs text-red-600">{d.error_message}</p>
                    )}
                  </td>
                  <td className="td">
                    <ConfidenceBadge
                      value={d.global_confidence}
                      verified={d.status === "valide" || d.status === "integre"}
                      pending={["uploaded", "processing", "erreur"].includes(d.status)}
                    />
                  </td>
                  <td className="td">
                    <AnomalyCount doc={d} />
                  </td>
                  <td className="td text-slate-500">{fmtDate(d.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Affichage mobile */}
      <div className="min-w-0 space-y-3 md:hidden">
        {visible.map((d) => (
          <Link key={d.id} to={`/documents/${d.id}`} className="card block min-w-0 p-4">
            <div className="flex items-start justify-between gap-2">
              <p className="min-w-0 truncate font-medium text-slate-900" dir="auto">
                {d.filename}
              </p>
              <div className="flex flex-wrap items-center gap-1">
                <StatusBadge status={d.status} />
                {d.escalated && (
                  <span className="rounded-full bg-fuchsia-100 px-2 py-0.5 text-xs font-medium text-fuchsia-700">
                    Escaladé
                  </span>
                )}
                <RiskBadge score={d.fraud_score} />
              </div>
            </div>
            {d.status === "erreur" && d.error_message && <p className="mt-1 text-xs text-red-600">{d.error_message}</p>}
            <p className="mt-1 text-xs text-slate-500">
              {typeLabel(d.doc_type, d.doc_type_label)} · {fileFormat(d.filename, d.mime_type)} ·{" "}
              {fileSizeLabel(d.size_bytes)} · {fmtDate(d.created_at)}
            </p>
            <div className="mt-2 flex items-center justify-between text-xs">
              <ConfidenceBadge
                value={d.global_confidence}
                verified={d.status === "valide" || d.status === "integre"}
                pending={["uploaded", "processing", "erreur"].includes(d.status)}
              />
              <AnomalyCount doc={d} long />
            </div>
          </Link>
        ))}
      </div>

      {/* --- PAGINATION EN BAS --- */}
      <div className="mt-4 flex flex-col sm:flex-row items-center justify-between gap-3 border-t border-slate-100 pt-4">
        <div className="text-sm text-slate-500">
          Affichage de <span className="font-semibold text-slate-900">{visible.length}</span> sur{" "}
          <span className="font-semibold text-slate-900">{data?.length ?? 0}</span> documents
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Précédent
          </button>
          <span className="px-2 text-sm text-slate-600">
            Page {page} / {totalPages || 1}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages || totalPages === 0}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Suivant
          </button>
        </div>
      </div>
    </div>
  );
}
