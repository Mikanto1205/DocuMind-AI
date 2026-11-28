import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  CalendarDays,
  CheckCircle2,
  Database,
  Download,
  Eye,
  FileText,
  List,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  type LucideIcon,
} from "lucide-react";
import { api, downloadBlob } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { NumberedPager } from "@/shared/components/NumberedPager";
import { useFetch } from "@/shared/hooks/useFetch";
import { fmtDate, STATUS_LABELS, typeLabel } from "@/shared/utils";
import type { RefCandidate, RefCase, RefOverview } from "@/features/quality/types";
import { useAct } from "@/features/quality/hooks/useAct";
import { Notice } from "@/features/quality/components/Notice";
import { ReferenceDetail } from "@/features/quality/components/ReferenceDetail";
import { ReferenceEditDialog } from "@/features/quality/components/ReferenceEditDialog";
import { displayName, refTypeStyle } from "@/features/quality/refTypes";

const UNKNOWN = "Historique indisponible";
const PAGE_SIZE = 4; // comme Documents, Validation, Exceptions, Anomalies et Historique des envois

const PERIODS: [string, string][] = [
  ["", "Toutes dates"],
  ["7", "7 derniers jours"],
  ["30", "30 derniers jours"],
  ["365", "12 derniers mois"],
];

function StatTile({
  icon: Icon,
  tone,
  value,
  label,
  hint,
  labelFirst = false,
  note,
  children,
}: {
  icon: LucideIcon;
  tone: string;
  value: ReactNode;
  label: string;
  hint?: string;
  /** Libellé au-dessus d'une valeur textuelle (date), qui peut passer à la ligne. */
  labelFirst?: boolean;
  /** Précision affichée sous le libellé (formule, détail). */
  note?: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm" title={hint}>
      <span className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ${tone}`}>
        <Icon size={24} />
      </span>
      {labelFirst ? (
        <div className="min-w-0 flex-1">
          <p className="text-sm text-slate-500">{label}</p>
          <p className="mt-0.5 font-semibold text-slate-900">{value}</p>
        </div>
      ) : (
        <div className="min-w-0 flex-1">
          <p className="truncate text-2xl font-bold tabular-nums text-slate-900">{value}</p>
          <p className="truncate text-sm text-slate-500">{label}</p>
          {note && <p className="truncate text-xs text-slate-400">{note}</p>}
        </div>
      )}
      {children}
    </div>
  );
}

const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join("");

/** Section « Jeu de référence » : statistiques, ajout, tableau filtrable, panneau détaillé, modification, retrait. */
export function ReferenceSet({ manage, onChange }: { manage: boolean; onChange: () => Promise<void> }) {
  const [msg, act] = useAct();
  const ref = useFetch<RefOverview>("/quality/reference");
  const cands = useFetch<RefCandidate[]>(manage ? "/quality/reference/candidates" : null);
  const [pick, setPick] = useState("");
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [period, setPeriod] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [editing, setEditing] = useState<RefCase | null>(null);
  const [removing, setRemoving] = useState<RefCase | null>(null);

  const cases = useMemo(() => ref.data?.cases ?? [], [ref.data]);
  const stats = ref.data?.stats;
  const pending = !ref.data && ref.loading;
  const stat = (v: ReactNode) =>
    pending ? (
      <span className="inline-block h-7 w-14 animate-pulse rounded bg-slate-200" aria-label="Chargement" />
    ) : (
      (v ?? "—")
    );
  const types = useMemo(
    () =>
      [...new Map(cases.map((c) => [c.doc_type, typeLabel(c.doc_type, c.doc_type_label)])).entries()].sort((a, b) =>
        a[1].localeCompare(b[1], "fr"),
      ),
    [cases],
  );
  const shown = useMemo(() => {
    const needle = search.trim().toLowerCase();
    const since = period ? Date.now() - Number(period) * 86_400_000 : 0;
    return cases.filter(
      (c) =>
        (!needle || c.name.toLowerCase().includes(needle)) &&
        (!type || c.doc_type === type) &&
        (!since || (!!c.validated_at && new Date(c.validated_at).getTime() >= since)),
    );
  }, [cases, search, type, period]);
  const open = cases.find((c) => c.id === openId) ?? null;

  // 4 documents par page ; la recherche, les filtres et l'export portent toujours sur toute la liste filtrée
  const [page, setPage] = useState(1);
  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const visible = shown.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  useEffect(() => setPage(1), [search, type, period]); // nouvelle recherche ou nouveau filtre : première page
  useEffect(() => {
    setPage((p) => Math.min(p, pages)); // document retiré du jeu : jamais une page vide au-delà de la dernière
  }, [pages]);

  const refresh = async () => {
    await ref.reload();
    if (manage) await cands.reload();
    await onChange();
  };
  const remove = async (c: RefCase) =>
    act(async () => {
      await api.delete(`/quality/reference/${c.id}`);
      if (openId === c.id) setOpenId(null);
      await refresh();
    }, "Document retiré du jeu de référence");
  const save = async (c: RefCase, values: Record<string, string>) => {
    await api.put(`/quality/reference/${c.id}`, { expected: values });
    await refresh();
  };
  const exportCsv = () =>
    act(
      () =>
        downloadBlob("/quality/reference/export", "jeu_reference.csv", {
          search: search.trim() || undefined,
          doc_type: type || undefined,
          days: period || undefined,
        }),
      "Export téléchargé",
    );

  return (
    <div className="card space-y-5 p-4 sm:p-5">
      {/* En-tête */}
      <div>
        <div className="flex items-start gap-4">
          <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-blue-600 text-white shadow-md shadow-blue-200">
            <Database size={32} />
          </span>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-2xl font-bold text-slate-900">Jeu de référence</h2>
              {cases.length > 0 ? (
                <span
                  className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-100"
                  title="Le jeu contient des cas : les évaluations peuvent être lancées"
                >
                  <CheckCircle2 size={13} />
                  Actif
                </span>
              ) : (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">Vide</span>
              )}
            </div>
            <p className="mt-1 text-sm text-slate-500">
              Gestion des documents validés servant de vérité terrain pour l'évaluation de DocuMind AI.
            </p>
          </div>
        </div>
      </div>

      {/* Statistiques */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatTile
          icon={FileText}
          tone="bg-blue-50 text-blue-600"
          value={stat(stats?.documents)}
          label="Documents de référence"
        />
        <StatTile icon={List} tone="bg-blue-50 text-blue-600" value={stat(stats?.fields)} label="Champs de référence" />
        <StatTile
          icon={CheckCircle2}
          tone="bg-emerald-50 text-emerald-600"
          value={stat(stats?.coverage == null ? null : `${stats.coverage.toLocaleString("fr-FR")} %`)}
          label="Taux de couverture"
          note={stats ? `${stats.fields_filled} champs renseignés / ${stats.fields_expected} attendus` : undefined}
          hint="Champs de référence renseignés ÷ champs attendus (champs des documents sources, y compris les champs obligatoires restés vides)"
        />
        <StatTile
          icon={CalendarDays}
          tone="bg-violet-50 text-violet-600"
          value={stat(stats ? fmtDate(stats.last_update) : null)}
          label="Dernière mise à jour"
          labelFirst
        >
          <button
            type="button"
            className="rounded-lg p-1.5 text-blue-600 hover:bg-blue-50"
            onClick={() => refresh()}
            aria-label="Actualiser"
            title="Actualiser"
          >
            <RefreshCw size={18} className={ref.loading ? "animate-spin" : ""} />
          </button>
        </StatTile>
      </div>

      {ref.error && (
        <p
          role="alert"
          className="flex flex-wrap items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700"
        >
          Données du jeu de référence indisponibles : {ref.error}
          <button type="button" className="font-medium underline" onClick={() => ref.reload()}>
            Réessayer
          </button>
        </p>
      )}

      {/* Ajout */}
      {manage && (
        <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-4">
          <div className="flex items-start gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-blue-600 text-white">
              <Plus size={18} />
            </span>
            <div className="min-w-0 flex-1 space-y-3">
              <div>
                <p className="font-semibold text-blue-900">Ajouter un document</p>
                <p className="text-xs text-slate-600">
                  Sélectionnez un document déjà validé pour l'ajouter au jeu de référence
                </p>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row">
                <select
                  className="input"
                  value={pick}
                  onChange={(e) => setPick(e.target.value)}
                  aria-label="Document à ajouter"
                  disabled={!cands.data?.length}
                >
                  <option value="">
                    {cands.loading && !cands.data
                      ? "Chargement des documents validés…"
                      : cands.data?.length === 0
                        ? "Aucun document disponible"
                        : "Choisir un document validé…"}
                  </option>
                  {cands.data?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {typeLabel(c.doc_type, c.doc_type_label)} · {c.filename}
                      {c.status !== "valide" ? ` (${STATUS_LABELS[c.status] ?? c.status})` : ""}
                    </option>
                  ))}
                </select>
                <button
                  className="btn-primary shrink-0"
                  disabled={!pick}
                  onClick={() =>
                    act(async () => {
                      await api.post("/quality/reference", { document_id: pick });
                      setPick("");
                      await refresh();
                    }, "Ajouté au jeu de référence")
                  }
                >
                  <Plus size={16} />
                  Ajouter
                </button>
              </div>
              {cands.error && <p className="text-sm text-red-600">{cands.error}</p>}
              {cands.data?.length === 0 && (
                <p className="text-sm text-slate-600">
                  Tous les documents validés sont déjà présents dans le jeu de référence.
                </p>
              )}
            </div>
          </div>
        </div>
      )}

      <Notice msg={msg} />

      {/* Tableau */}
      <div className="space-y-3">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <h3 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <FileText size={20} className="text-slate-500" />
            Documents de référence ({shown.length !== cases.length ? `${shown.length} / ` : ""}
            {cases.length})
          </h3>
          <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            <label className="relative sm:w-56">
              <Search
                size={16}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              />
              <input
                className="input !pl-9"
                placeholder="Rechercher un document…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                aria-label="Rechercher un document"
              />
            </label>
            <select
              className="input sm:!w-44"
              value={type}
              onChange={(e) => setType(e.target.value)}
              aria-label="Filtrer par type"
            >
              <option value="">Tous types</option>
              {types.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
            <select
              className="input sm:!w-44"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              aria-label="Filtrer par date de validation"
            >
              {PERIODS.map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
            <button className="btn-secondary shrink-0" onClick={exportCsv} disabled={shown.length === 0}>
              <Download size={16} />
              Exporter
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {["Document", "Type", "Nombre de champs", "Date de validation", "Validé par", "Statut", "Actions"].map(
                  (h) => (
                    <th key={h} className={`th !px-3 ${h === "Actions" ? "text-center" : ""}`}>
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ref.loading && !ref.data && (
                <tr>
                  <td className="td !px-3 text-slate-500" colSpan={7}>
                    Chargement…
                  </td>
                </tr>
              )}
              {ref.error && (
                <tr>
                  <td className="td !px-3 text-red-600" colSpan={7}>
                    {ref.error}
                  </td>
                </tr>
              )}
              {ref.data && shown.length === 0 && (
                <tr>
                  <td className="td !px-3 text-slate-500" colSpan={7}>
                    {cases.length === 0
                      ? "Aucun document dans le jeu pour l'instant."
                      : "Aucun document ne correspond aux filtres."}
                  </td>
                </tr>
              )}
              {visible.map((c) => {
                const [Icon, color, badge] = refTypeStyle(c.doc_type);
                const status = c.doc_status ?? "valide";
                return (
                  <tr
                    key={c.id}
                    className={`cursor-pointer transition-colors hover:bg-slate-50 ${openId === c.id ? "bg-blue-50/60" : ""}`}
                    onClick={() => setOpenId(openId === c.id ? null : c.id)}
                  >
                    <td className="td !px-3">
                      <span
                        className="flex min-w-44 max-w-xs items-center gap-2.5 font-medium text-slate-800"
                        title={c.name}
                      >
                        <Icon size={18} className={`shrink-0 ${color}`} />
                        <span className="line-clamp-2">{displayName(c.name)}</span>
                      </span>
                    </td>
                    <td className="td !px-3">
                      <span
                        className={`inline-block max-w-40 truncate whitespace-nowrap rounded-full px-2.5 py-0.5 align-middle text-xs font-medium ring-1 ${badge}`}
                        title={typeLabel(c.doc_type, c.doc_type_label)}
                      >
                        {typeLabel(c.doc_type, c.doc_type_label)}
                      </span>
                    </td>
                    <td className="td !px-3 tabular-nums">{c.fields}</td>
                    <td className="td !px-3 whitespace-nowrap text-slate-600">
                      {c.validated_at ? fmtDate(c.validated_at) : <i className="text-slate-400">{UNKNOWN}</i>}
                    </td>
                    <td className="td !px-3">
                      {c.validated_by ? (
                        <span className="flex items-center gap-2 whitespace-nowrap">
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-blue-600 text-[10px] font-semibold text-white">
                            {initials(c.validated_by)}
                          </span>
                          {c.validated_by}
                        </span>
                      ) : (
                        <i className="text-slate-400">{UNKNOWN}</i>
                      )}
                    </td>
                    <td className="td !px-3">
                      <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-100">
                        <CheckCircle2 size={13} />
                        {STATUS_LABELS[status] ?? status}
                      </span>
                    </td>
                    <td className="td !px-3" onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center justify-center gap-1.5">
                        <button
                          type="button"
                          className="btn-secondary !px-3 !py-1.5 text-xs"
                          onClick={() => setOpenId(c.id)}
                          aria-pressed={openId === c.id}
                        >
                          <Eye size={15} />
                          Détails
                        </button>
                        {manage && (
                          <>
                            <button
                              type="button"
                              className="btn-secondary !p-2"
                              onClick={() => setEditing(c)}
                              aria-label={`Modifier les valeurs de ${c.name}`}
                              title="Modifier les valeurs"
                            >
                              <Pencil size={15} />
                            </button>
                            <button
                              type="button"
                              className="btn-secondary !p-2 hover:!border-red-200 hover:!bg-red-50 hover:!text-red-600"
                              onClick={() => setRemoving(c)}
                              aria-label={`Retirer ${c.name} du jeu`}
                              title="Retirer du jeu"
                            >
                              <Trash2 size={15} />
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {/* Pagination seulement s'il y a plus d'une page */}
        {shown.length > PAGE_SIZE && (
          <NumberedPager
            page={page}
            pageSize={PAGE_SIZE}
            total={shown.length}
            onPage={setPage}
            label="Pagination des documents de référence"
          />
        )}
      </div>

      {open && (
        <ReferenceDetail
          key={open.id}
          item={open}
          manage={manage}
          onEdit={() => setEditing(open)}
          onRemove={() => setRemoving(open)}
          onClose={() => setOpenId(null)}
        />
      )}

      {editing && (
        <ReferenceEditDialog
          item={editing}
          onSave={async (values) => {
            await save(editing, values);
            await act(() => Promise.resolve(), "Valeurs de référence enregistrées");
          }}
          onClose={() => setEditing(null)}
        />
      )}
      {removing && (
        <ConfirmDialog
          title="Retirer du jeu de référence"
          message={
            <>
              Retirer « {displayName(removing.name)} » du jeu de référence ? Le document reste dans le système ; seules
              ses valeurs de référence ne serviront plus aux évaluations.
            </>
          }
          confirmLabel="Retirer du jeu"
          onConfirm={() => remove(removing)}
          onClose={() => setRemoving(null)}
        />
      )}
    </div>
  );
}
