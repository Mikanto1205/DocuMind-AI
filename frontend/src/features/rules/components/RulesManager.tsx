import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  CirclePause,
  Copy,
  Eye,
  FileText,
  FlaskConical,
  History,
  Lightbulb,
  ListChecks,
  Pencil,
  Plus,
  Power,
  Search,
  Settings2,
  Trash2,
  X,
  type LucideIcon,
} from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { ActionMenu } from "@/shared/components/ActionMenu";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { useDocTypes } from "@/features/documents/hooks/useDocTypes";
import { CategoryDonut } from "@/features/rules/components/CategoryDonut";
import { RuleDetail } from "@/features/rules/components/RuleDetail";
import { RuleForm } from "@/features/rules/components/RuleForm";
import { RuleHistory } from "@/features/rules/components/RuleHistory";
import { RuleTester } from "@/features/rules/components/RuleTester";
import { SuggestionsPanel } from "@/features/rules/components/SuggestionsPanel";
import { CATEGORIES, categoryLabel, fmtDateTime, SEVERITIES, STATUSES } from "@/features/rules/labels";
import type { Category, Rule, RuleStatus, Severity } from "@/features/rules/types";

const PER_PAGE = 8;
type Indicator = "all" | "active" | "desactivee" | "verifier";

interface Filters {
  indicator: Indicator;
  category: Category | "all";
  search: string;
  docType: string;
  status: RuleStatus | "";
  severity: Severity | "";
}
const NO_FILTERS: Filters = { indicator: "all", category: "all", search: "", docType: "", status: "", severity: "" };

function StatCard({
  icon: Icon,
  value,
  label,
  hint,
  tone,
  active,
  onClick,
}: {
  icon: LucideIcon;
  value: number | string;
  label: string;
  hint: string;
  tone: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex items-center gap-4 rounded-xl border p-4 text-left transition hover:-translate-y-0.5 hover:shadow-md ${tone} ${
        active ? "ring-2 ring-violet-400 ring-offset-1" : ""
      }`}
    >
      <Icon size={34} className="shrink-0" strokeWidth={1.8} />
      <span className="min-w-0 flex-1">
        <span className="block text-2xl font-bold tabular-nums text-slate-900">{value}</span>
        <span className="block font-medium text-slate-800">{label}</span>
        <span className="block text-xs text-slate-500">{hint}</span>
      </span>
      <ChevronRight size={18} className="shrink-0 text-slate-400" />
    </button>
  );
}

/** Gestion des règles métier : statistiques, filtres, tableau paginé, formulaire, simulation et historique.
 * Lecture pour admin et superviseur ; modification réservée aux administrateurs (vérifié par le serveur). */
type Part = "regles" | "suggestions" | "historique";

export function RulesManager({ canEdit }: { canEdit: boolean }) {
  const { data, loading, error, reload } = useFetch<Rule[]>("/rules");
  // Trois parties dans la même page : règles enregistrées, suggestions à examiner, historique des décisions
  const [part, setPart] = useState<Part>("regles");
  const [summaryKey, setSummaryKey] = useState(0);
  const summary = useFetch<{ pending: number }>("/rules/suggestions/summary", { k: summaryKey || undefined });
  const pendingCount = summary.data?.pending ?? 0;
  const rules = useMemo(() => data ?? [], [data]);
  const docTypes = useDocTypes();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const [viewing, setViewing] = useState<Rule | null>(null);
  const [deleting, setDeleting] = useState<Rule | null>(null);
  const [testRule, setTestRule] = useState("");
  const [version, setVersion] = useState(0); // rafraîchit l'historique après chaque action
  const [toast, setToast] = useState<{ text: string; error?: boolean } | null>(null);

  const notify = useCallback((text: string, isError = false) => {
    setToast({ text, error: isError });
    setTimeout(() => setToast((t) => (t?.text === text ? null : t)), 3500);
  }, []);
  const refresh = () => {
    reload();
    setVersion((v) => v + 1);
  };
  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));
  useEffect(() => setPage(1), [filters]);

  const typeName = (t: string) => (t === "*" ? "Tous les types" : (docTypes.find(([k]) => k === t)?.[1] ?? t));

  // ─── Statistiques (sur les règles renvoyées par le serveur) ───
  const stats = {
    total: rules.length,
    active: rules.filter((r) => r.status === "active").length,
    off: rules.filter((r) => !r.active).length,
    check: rules.filter((r) => r.problems.length > 0).length,
  };
  const byCategory = (Object.keys(CATEGORIES) as Category[]).map(
    (c) => [c, rules.filter((r) => r.category === c).length] as const,
  );

  // ─── Filtres combinés ───
  const filtered = useMemo(() => {
    const q = filters.search.trim().toLowerCase();
    return rules.filter(
      (r) =>
        (filters.indicator === "all" ||
          (filters.indicator === "active" && r.status === "active") ||
          (filters.indicator === "desactivee" && !r.active) ||
          (filters.indicator === "verifier" && r.problems.length > 0)) &&
        (filters.category === "all" || r.category === filters.category) &&
        (!q ||
          r.name.toLowerCase().includes(q) ||
          (r.description ?? "").toLowerCase().includes(q) ||
          r.field.includes(q)) &&
        (!filters.docType || r.doc_type === filters.docType) &&
        (!filters.status || r.status === filters.status) &&
        (!filters.severity || r.severity === filters.severity),
    );
  }, [rules, filters]);
  const pages = Math.max(1, Math.ceil(filtered.length / PER_PAGE));
  const current = Math.min(page, pages);
  const visible = filtered.slice((current - 1) * PER_PAGE, current * PER_PAGE);
  const filtering = JSON.stringify(filters) !== JSON.stringify(NO_FILTERS);

  // ─── Actions ───
  const toggle = async (r: Rule) => {
    try {
      await api.patch(`/rules/${r.id}`, { active: !r.active });
      notify(r.active ? `« ${r.name} » désactivée` : `« ${r.name} » activée`);
      refresh();
    } catch (e) {
      notify(errMsg(e), true);
    }
  };
  const duplicate = async (r: Rule) => {
    try {
      const res = await api.post<Rule>(`/rules/${r.id}/duplicate`);
      notify(`Copie créée (désactivée) : « ${res.data.name} »`);
      refresh();
    } catch (e) {
      notify(errMsg(e), true);
    }
  };
  const remove = async (r: Rule) => {
    try {
      await api.delete(`/rules/${r.id}`);
      notify(`Règle « ${r.name} » supprimée`);
      if (testRule === r.id) setTestRule("");
      refresh();
    } catch (e) {
      notify(errMsg(e), true);
      throw e;
    }
  };
  const openTest = (r: Rule) => {
    setViewing(null);
    setTestRule(r.id);
    document.getElementById("rule-tester")?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const SELECT =
    "rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm text-slate-700 outline-none focus:border-violet-500";

  return (
    <div className="space-y-5">
      {/* ─── En-tête ─── */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="rounded-xl bg-violet-600 p-2.5 text-white shadow-sm">
            <Settings2 size={26} />
          </span>
          <div>
            <h2 className="text-2xl font-bold text-slate-900">Gestion des règles métier</h2>
            <p className="text-sm text-slate-500">
              Configurez les contrôles et les conditions appliqués à vos documents.
            </p>
          </div>
        </div>
        {canEdit && (
          <button
            type="button"
            className="btn-primary !bg-violet-600 hover:!bg-violet-700"
            onClick={() => setEditing("new")}
          >
            <Plus size={16} />
            Nouvelle règle
          </button>
        )}
      </header>

      {/* ─── Statistiques (cliquables : filtrent le tableau) ─── */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          icon={CircleCheck}
          value={loading && !data ? "…" : stats.active}
          label="Règles actives"
          hint="En cours d'application"
          tone="border-emerald-100 bg-emerald-50/60 text-emerald-600"
          active={filters.indicator === "active"}
          onClick={() => {
            setPart("regles");
            set({ indicator: filters.indicator === "active" ? "all" : "active" });
          }}
        />
        <StatCard
          icon={Lightbulb}
          value={summary.loading && !summary.data ? "…" : pendingCount}
          label="Suggestions en attente"
          hint="Propositions à examiner"
          tone="border-violet-100 bg-violet-50/60 text-violet-600"
          active={part === "suggestions"}
          onClick={() => setPart("suggestions")}
        />
        <StatCard
          icon={CirclePause}
          value={loading && !data ? "…" : stats.off}
          label="Règles inactives"
          hint="Non appliquées"
          tone="border-slate-200 bg-slate-50 text-slate-500"
          active={filters.indicator === "desactivee"}
          onClick={() => {
            setPart("regles");
            set({ indicator: filters.indicator === "desactivee" ? "all" : "desactivee" });
          }}
        />
        <StatCard
          icon={AlertTriangle}
          value={loading && !data ? "…" : stats.check}
          label="À vérifier"
          hint="Erreurs, conflits ou doublons"
          tone="border-orange-100 bg-orange-50/60 text-orange-500"
          active={filters.indicator === "verifier"}
          onClick={() => {
            setPart("regles");
            set({ indicator: filters.indicator === "verifier" ? "all" : "verifier" });
          }}
        />
      </section>

      {/* ─── Trois parties de la page (pas de nouvelle page ni de nouvelle rubrique) ─── */}
      <div className="flex flex-wrap gap-1 border-b border-slate-200" role="tablist" aria-label="Parties de la page">
        {(
          [
            ["regles", "Mes règles métier", ListChecks, rules.length],
            ["suggestions", "Suggestions de règles", Lightbulb, pendingCount],
            ["historique", "Historique", History, null],
          ] as const
        ).map(([k, label, Icon, n]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={part === k}
            onClick={() => setPart(k)}
            className={`-mb-px inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors ${
              part === k
                ? "border-violet-600 text-violet-700"
                : "border-transparent text-slate-600 hover:text-slate-900"
            }`}
          >
            <Icon size={16} aria-hidden />
            {label}
            {n !== null && (
              <span
                className={`rounded-full px-1.5 text-xs ${
                  k === "suggestions" && n > 0 ? "bg-violet-600 text-white" : "bg-slate-100 text-slate-600"
                }`}
              >
                {n}
              </span>
            )}
          </button>
        ))}
      </div>

      {part === "suggestions" && (
        <SuggestionsPanel
          canDecide={canEdit}
          typeName={typeName}
          onChanged={() => {
            setSummaryKey((k) => k + 1);
            refresh();
          }}
        />
      )}
      {part === "historique" && <RuleHistory version={version} limit={100} />}

      {part === "regles" && (
        <>
          {/* ─── Catégories et filtres ─── */}
          <section className="flex flex-wrap items-center gap-2">
            <div className="flex flex-1 flex-wrap gap-1.5" role="tablist" aria-label="Catégories">
              {[["all", stats.total] as const, ...byCategory].map(([c, n]) => (
                <button
                  key={c}
                  type="button"
                  role="tab"
                  aria-selected={filters.category === c}
                  onClick={() => set({ category: c })}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium transition ${
                    filters.category === c
                      ? "bg-violet-600 text-white shadow-sm"
                      : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {c === "all" ? "Toutes" : CATEGORIES[c].label}
                  <span
                    className={`rounded-full px-1.5 text-xs ${filters.category === c ? "bg-white/20" : "bg-slate-100 text-slate-500"}`}
                  >
                    {n}
                  </span>
                </button>
              ))}
            </div>
            <label className="relative">
              <Search
                size={15}
                className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400"
              />
              <input
                type="search"
                value={filters.search}
                onChange={(e) => set({ search: e.target.value })}
                placeholder="Rechercher une règle…"
                aria-label="Rechercher une règle"
                className="w-56 rounded-lg border border-slate-200 bg-white py-2 pl-8 pr-2 text-sm outline-none focus:border-violet-500"
              />
            </label>
          </section>
          <section className="flex flex-wrap items-center gap-2 text-sm">
            <select
              className={SELECT}
              value={filters.docType}
              onChange={(e) => set({ docType: e.target.value })}
              aria-label="Type de document"
            >
              <option value="">Tous les types de document</option>
              <option value="*">Règles « tous types »</option>
              {docTypes.map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
            <select
              className={SELECT}
              value={filters.status}
              onChange={(e) => set({ status: e.target.value as Filters["status"] })}
              aria-label="Statut"
            >
              <option value="">Tous les statuts</option>
              {Object.entries(STATUSES).map(([k, s]) => (
                <option key={k} value={k}>
                  {s.label}
                </option>
              ))}
            </select>
            <select
              className={SELECT}
              value={filters.severity}
              onChange={(e) => set({ severity: e.target.value as Filters["severity"] })}
              aria-label="Gravité"
            >
              <option value="">Toutes les gravités</option>
              {Object.entries(SEVERITIES).map(([k, s]) => (
                <option key={k} value={k}>
                  {s.label}
                </option>
              ))}
            </select>
            {filtering && (
              <button
                type="button"
                onClick={() => setFilters(NO_FILTERS)}
                className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-800"
              >
                <X size={14} />
                Réinitialiser les filtres
              </button>
            )}
          </section>

          {/* ─── Tableau ─── */}
          <section className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[960px] text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-left text-slate-600">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Règle</th>
                    <th className="px-3 py-3 font-semibold">Condition</th>
                    <th className="px-3 py-3 font-semibold">Catégorie</th>
                    <th className="px-3 py-3 font-semibold">Type de document</th>
                    <th className="px-3 py-3 font-semibold">Statut</th>
                    <th className="px-3 py-3 font-semibold">Gravité</th>
                    <th className="px-3 py-3 font-semibold">Dernière modification</th>
                    <th className="px-3 py-3 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {error && (
                    <tr>
                      <td colSpan={8} className="px-4 py-6 text-center text-red-600">
                        {error}
                      </td>
                    </tr>
                  )}
                  {loading && !data && (
                    <tr>
                      <td colSpan={8} className="p-4">
                        <div className="shimmer h-24 rounded-lg" />
                      </td>
                    </tr>
                  )}
                  {data && visible.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                        {rules.length === 0
                          ? "Aucune règle pour l'instant : créez la première avec « Nouvelle règle »."
                          : "Aucune règle ne correspond aux filtres."}
                      </td>
                    </tr>
                  )}
                  {visible.map((r) => {
                    const st = STATUSES[r.status];
                    const warn = r.problems.length > 0;
                    return (
                      <tr
                        key={r.id}
                        className={`transition *:align-top hover:bg-violet-50/30 ${r.active ? "" : "text-slate-500"}`}
                      >
                        {/* Règle : le nom seul (un pictogramme signale un problème à vérifier) */}
                        <td className="max-w-[15rem] px-4 py-3 align-top">
                          <button
                            type="button"
                            onClick={() => setViewing(r)}
                            className="inline-flex items-start gap-1.5 text-left font-semibold text-slate-900 hover:text-violet-700"
                          >
                            {r.name}
                            {warn && (
                              <AlertTriangle
                                size={14}
                                className={`mt-0.5 shrink-0 ${r.status === "erreur" ? "text-red-500" : "text-orange-500"}`}
                                aria-label="Règle à vérifier"
                              />
                            )}
                          </button>
                          <span
                            className={`mt-1 block w-fit rounded-full px-1.5 py-px text-[11px] font-medium ${
                              r.origin === "suggestion" ? "bg-violet-50 text-violet-700" : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {r.origin === "suggestion" ? "Issue d'une suggestion" : "Créée manuellement"}
                          </span>
                        </td>
                        {/* Rôle de la condition : ce que la règle contrôle, puis sa description si elle existe */}
                        <td className="min-w-[16rem] max-w-[26rem] px-3 py-3 align-top">
                          <p className="text-slate-700" title={r.condition}>
                            {r.condition}
                          </p>
                          {r.description && (
                            <p className="mt-1 line-clamp-2 text-xs text-slate-500" title={r.description}>
                              {r.description}
                            </p>
                          )}
                          {warn && (
                            <p
                              className={`mt-1 flex items-center gap-1 text-xs ${r.status === "erreur" ? "text-red-600" : "text-orange-600"}`}
                              title={r.problems.map((p) => p.message).join("\n")}
                            >
                              <AlertTriangle size={12} className="shrink-0" />
                              {r.problems[0].message.split(" : ")[0]}
                              {r.problems.length > 1 && ` (+${r.problems.length - 1})`}
                            </p>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <span
                            className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ${r.category ? CATEGORIES[r.category].tone : "bg-slate-50 text-slate-500 ring-slate-200"}`}
                          >
                            {categoryLabel(r.category)}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <span className="flex items-center gap-1.5 whitespace-nowrap text-slate-700">
                            <FileText size={14} className="text-slate-400" />
                            {typeName(r.doc_type)}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <span
                            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${st.tone}`}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${st.dot}`} />
                            {st.label}
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <span
                            className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-medium ${SEVERITIES[r.severity].tone}`}
                            title={SEVERITIES[r.severity].help}
                          >
                            {SEVERITIES[r.severity].label}
                          </span>
                        </td>
                        <td className="whitespace-nowrap px-3 py-3 text-slate-600">
                          {fmtDateTime(r.updated_at)}
                          {r.updated_by && <span className="block text-xs text-slate-400">par {r.updated_by}</span>}
                        </td>
                        <td className="px-3 py-3 text-right">
                          <ActionMenu
                            label={`Actions sur « ${r.name} »`}
                            actions={[
                              { label: "Voir les détails", icon: Eye, onSelect: () => setViewing(r) },
                              { label: "Tester", icon: FlaskConical, onSelect: () => openTest(r) },
                              ...(canEdit
                                ? [
                                    { label: "Modifier", icon: Pencil, onSelect: () => setEditing(r) },
                                    { label: "Dupliquer", icon: Copy, onSelect: () => duplicate(r) },
                                    {
                                      label: r.active ? "Désactiver" : "Activer",
                                      icon: Power,
                                      onSelect: () => toggle(r),
                                    },
                                    { label: "Supprimer", icon: Trash2, onSelect: () => setDeleting(r), danger: true },
                                  ]
                                : []),
                            ]}
                          />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 px-4 py-3 text-sm text-slate-500">
              <span>
                {filtered.length === 0
                  ? "0 règle"
                  : `${(current - 1) * PER_PAGE + 1}–${Math.min(current * PER_PAGE, filtered.length)} sur ${filtered.length} règle(s)`}
                {filtered.length !== rules.length && ` (${rules.length} au total)`}
              </span>
              {pages > 1 && (
                <nav className="flex items-center gap-1" aria-label="Pagination des règles">
                  <button
                    type="button"
                    className="rounded-md border border-slate-200 p-1.5 hover:bg-slate-50 disabled:opacity-40"
                    disabled={current === 1}
                    onClick={() => setPage(current - 1)}
                    aria-label="Page précédente"
                  >
                    <ChevronLeft size={15} />
                  </button>
                  {Array.from({ length: pages }, (_, i) => i + 1).map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => setPage(p)}
                      aria-current={p === current ? "page" : undefined}
                      className={`h-8 min-w-8 rounded-md px-2 text-sm ${p === current ? "bg-violet-600 text-white" : "border border-slate-200 hover:bg-slate-50"}`}
                    >
                      {p}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="rounded-md border border-slate-200 p-1.5 hover:bg-slate-50 disabled:opacity-40"
                    disabled={current === pages}
                    onClick={() => setPage(current + 1)}
                    aria-label="Page suivante"
                  >
                    <ChevronRight size={15} />
                  </button>
                </nav>
              )}
            </div>
          </section>

          {/* ─── Test et répartition (l'historique a sa propre partie) ─── */}
          <section className="grid items-start gap-5 lg:grid-cols-2">
            <div id="rule-tester">
              <RuleTester rules={rules} ruleId={testRule} onRule={setTestRule} />
            </div>
            <CategoryDonut rules={rules} />
          </section>
        </>
      )}

      {/* ─── Fenêtres ─── */}
      {editing && (
        <RuleForm
          rule={editing === "new" ? null : editing}
          docTypes={docTypes}
          onClose={() => setEditing(null)}
          onSaved={(r, created) => {
            setEditing(null);
            notify(created ? `Règle « ${r.name} » créée` : `Règle « ${r.name} » enregistrée`);
            refresh();
          }}
        />
      )}
      {viewing && (
        <RuleDetail
          rule={viewing}
          canEdit={canEdit}
          onClose={() => setViewing(null)}
          onEdit={() => {
            setEditing(viewing);
            setViewing(null);
          }}
          onTest={() => openTest(viewing)}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Supprimer la règle ?"
          message={
            <>
              <p>
                « <b>{deleting.name}</b> » sera supprimée définitivement et ne s'appliquera plus aux prochains
                documents.
              </p>
              <p className="mt-2 text-slate-500">
                Les anomalies déjà levées restent sur les documents concernés. Pour suspendre la règle sans la perdre,
                désactivez-la plutôt.
              </p>
            </>
          }
          confirmLabel="Supprimer définitivement"
          onConfirm={() => remove(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
      {toast && (
        <div
          role="status"
          className={`fixed bottom-5 left-1/2 z-50 flex max-w-md -translate-x-1/2 animate-fade items-center gap-2 rounded-xl px-4 py-2.5 text-sm text-white shadow-lg ${
            toast.error ? "bg-red-600" : "bg-slate-900"
          }`}
        >
          {toast.text}
          <button type="button" onClick={() => setToast(null)} aria-label="Fermer">
            <X size={14} />
          </button>
        </div>
      )}
    </div>
  );
}
