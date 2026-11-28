import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, CheckCircle2, RotateCcw, Search, X } from "lucide-react";

import { ResolutionNote } from "@/features/anomalies/components/ResolutionNote";
import type { Anomaly } from "@/features/anomalies/types";
import { useAuth } from "@/features/auth/useAuth";
import { api, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { fmtDate, KIND_LABELS } from "@/shared/utils";

/** Catégories des anomalies ouvertes ; « Résolues » est une vue à part (historique des résolutions). */
const TABS: [string, string, (a: Anomaly) => boolean][] = [
  ["all", "Toutes", () => true],
  ["doublon", "Doublons", (a) => a.kind === "doublon"],
  ["montant", "Montants anormaux", (a) => a.kind === "montant_anormal"],
  ["fraude", "Fraude", (a) => a.kind === "fraude"],
  ["rapprochement", "Rapprochement", (a) => a.kind === "reconciliation"],
  ["incoh", "Incohérences", (a) => a.kind === "incoherence" || a.kind === "champ_manquant"],
];
const RESOLVED = "resolved";
const PAGE_SIZE = 4; // 2 colonnes × 2 lignes, comme Documents, Validation et Exceptions

/** Minuscules et sans accents : « Résolue » se trouve aussi en tapant « resolue ». */
const normalize = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Vrai si tous les mots saisis figurent dans le document, le type, le message, la gravité ou la résolution. */
function matches(a: Anomaly, words: string[]) {
  const text = normalize(
    [
      a.document_filename,
      KIND_LABELS[a.kind] ?? a.kind,
      a.message,
      a.severity,
      a.resolution_note,
      a.resolved_by_name,
    ].join(" "),
  );
  return words.every((w) => text.includes(w));
}

export default function Anomalies() {
  const { user } = useAuth();
  const [tab, setTab] = useState("all");
  const [search, setSearch] = useState("");
  const [err, setErr] = useState("");
  const { data, loading, reload } = useFetch<Anomaly[]>("/anomalies");
  const canDecide = user?.role === "superviseur" || user?.role === "admin";

  const words = normalize(search).split(/\s+/).filter(Boolean);
  const all = (data ?? []).filter((a) => matches(a, words));
  const open = all.filter((a) => !a.resolved);
  const resolved = all
    .filter((a) => a.resolved)
    .sort((x, y) => (y.resolved_at ?? "").localeCompare(x.resolved_at ?? ""));
  const showResolved = tab === RESOLVED;
  const list = showResolved ? resolved : open.filter(TABS.find((t) => t[0] === tab)![2]);

  // Pagination de la liste filtrée ; les compteurs des onglets restent calculés sur toutes les anomalies
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
  const visible = list.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [tab, search]); // nouvel onglet ou nouvelle recherche : première page
  useEffect(() => {
    setPage((p) => Math.min(p, pages)); // anomalie résolue ou rouverte : jamais de page vide
  }, [pages]);

  const act = async (fn: () => Promise<unknown>) => {
    setErr("");
    try {
      await fn();
      await reload();
    } catch (e) {
      setErr(errMsg(e));
    }
  };
  const resolve = (a: Anomaly) => {
    const note = window.prompt("Motif de la résolution (facultatif) : ex. « RIB confirmé par téléphone »", "");
    if (note !== null) act(() => api.post(`/anomalies/${a.id}/resolve`, { note }));
  };
  const reopen = (a: Anomaly) => {
    const reason = window.prompt("Pourquoi rouvrir cette anomalie ? ex. « Le fournisseur n'a pas confirmé »", "");
    if (reason !== null) act(() => api.post(`/anomalies/${a.id}/reopen`, { reason }));
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Analyse des documents</h1>
        <p className="text-sm text-slate-500">
          Doublons, fraude, rapprochements et incohérences détectés par les règles métier.
        </p>
      </div>

      <div className="relative">
        <Search size={16} className="pointer-events-none absolute left-3 top-3 text-slate-400" />
        <input
          type="search"
          className="input px-9 [&::-webkit-search-cancel-button]:hidden"
          placeholder="Rechercher (document, type, message, gravité, motif…)"
          aria-label="Rechercher une anomalie"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        {search && (
          <button
            type="button"
            className="absolute right-3 top-2.5 text-slate-400 hover:text-slate-600"
            aria-label="Effacer la recherche"
            onClick={() => setSearch("")}
          >
            <X size={16} />
          </button>
        )}
      </div>

      <div className="flex gap-2 overflow-x-auto pb-1" role="tablist">
        {TABS.map(([k, label, f]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`chip ${tab === k ? "chip-on" : ""}`}
          >
            {label} ({open.filter(f).length})
          </button>
        ))}
        <button
          role="tab"
          aria-selected={showResolved}
          onClick={() => setTab(RESOLVED)}
          className={`chip ml-auto shrink-0 ${showResolved ? "!border-emerald-600 !bg-emerald-600 !text-white" : "!border-emerald-300 !text-emerald-700"}`}
        >
          <CheckCircle2 size={14} className="mr-1 inline" />
          Résolues ({resolved.length})
        </button>
      </div>

      {showResolved && (
        <p className="text-sm text-slate-500">
          Anomalies déjà traitées, de la plus récente à la plus ancienne. Si une résolution n'est pas satisfaisante, un
          superviseur peut la <span className="font-medium">rouvrir</span> tant que le document n'est pas clôturé.
        </p>
      )}
      {err && <p className="text-sm text-red-600">{err}</p>}
      {loading && !data && <div className="shimmer h-24 rounded-xl" />}
      {data && list.length === 0 && (
        <p className="card p-6 text-center text-sm text-slate-500">
          {words.length > 0
            ? `Aucun résultat pour « ${search.trim()} » dans cette catégorie.`
            : showResolved
              ? "Aucune anomalie résolue pour l'instant."
              : "Aucune anomalie dans cette catégorie 🎉"}
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {visible.map((a) => (
          <div key={a.id} className={`card flex flex-col gap-3 p-4 ${a.resolved ? "border-emerald-200" : ""}`}>
            <div className="flex items-start gap-3">
              {a.resolved ? (
                <CheckCircle2 className="shrink-0 text-emerald-500" size={22} />
              ) : (
                <AlertCircle
                  className={`shrink-0 ${a.severity === "haute" ? "text-red-500" : a.severity === "info" ? "text-blue-400" : "text-amber-500"}`}
                  size={22}
                />
              )}
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-slate-900">{KIND_LABELS[a.kind] ?? a.kind}</p>
                <p className="mt-1 text-sm text-slate-600" dir="auto">
                  {a.message}
                </p>
                <p className="mt-2 truncate text-xs text-slate-400">
                  <bdi>{a.document_filename}</bdi> · détectée le {fmtDate(a.created_at)} · gravité {a.severity}
                </p>
                {a.resolved && <ResolutionNote anomaly={a} />}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to={`/documents/${a.document_id}`} className="btn-secondary !px-3 !py-1.5 text-xs">
                Voir le détail
              </Link>
              {a.related_document_id && (
                <Link to={`/documents/${a.related_document_id}`} className="btn-secondary !px-3 !py-1.5 text-xs">
                  Document lié
                </Link>
              )}
              {canDecide && !a.resolved && (
                <button className="btn-primary !px-3 !py-1.5 text-xs" onClick={() => resolve(a)}>
                  Marquer comme résolue
                </button>
              )}
              {canDecide && a.resolved && (
                <button className="btn-secondary !px-3 !py-1.5 text-xs" onClick={() => reopen(a)}>
                  <RotateCcw size={14} />
                  Rouvrir
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {list.length > 0 && (
        <NumberedPager
          page={page}
          pageSize={PAGE_SIZE}
          total={list.length}
          onPage={setPage}
          noun={list.length > 1 ? "anomalies" : "anomalie"}
          label="Pagination des anomalies"
        />
      )}
    </div>
  );
}
