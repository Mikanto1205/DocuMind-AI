import { useEffect, useState, type ReactNode } from "react";
import { BellRing, History, Lock, Save, SlidersHorizontal, Zap } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import { useToast } from "@/shared/components/toast/useToast";
import type { NotificationPrefs, Priority } from "@/features/notifications/types";
import { CATEGORY, EVENTS, PRIORITIES, PRIORITY } from "@/features/notifications/format";
import { notificationsChanged } from "@/features/notifications/store";
import { NotificationCenter } from "@/features/notifications/components/NotificationCenter";

function Section({
  icon,
  title,
  help,
  children,
}: {
  icon: ReactNode;
  title: string;
  help: string;
  children: ReactNode;
}) {
  return (
    <section className="border-t border-slate-100 pt-4 first:border-0 first:pt-0">
      <h3 className="flex items-center gap-2 font-semibold text-slate-900">
        {icon}
        {title}
      </h3>
      <p className="mt-0.5 text-xs text-slate-500">{help}</p>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function Toggle({
  checked,
  onChange,
  label,
  help,
  locked,
  title,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  help?: string;
  locked?: boolean;
  title?: string;
}) {
  return (
    <label
      title={title}
      className={`flex items-start gap-3 rounded-lg px-2 py-1.5 ${locked ? "" : "cursor-pointer hover:bg-slate-50"}`}
    >
      <input
        type="checkbox"
        role="switch"
        className="peer sr-only"
        checked={checked}
        disabled={locked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span
        className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition peer-focus-visible:ring-2 peer-focus-visible:ring-blue-500 peer-focus-visible:ring-offset-2 ${
          checked ? "bg-blue-600" : "bg-slate-300"
        } ${locked ? "opacity-60" : ""}`}
        aria-hidden
      >
        <span
          className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition ${checked ? "left-4" : "left-0.5"}`}
        />
      </span>
      <span className="min-w-0 text-sm">
        <span className="flex items-center gap-1.5 font-medium text-slate-800">
          {label}
          {locked && <Lock size={12} className="text-slate-400" aria-label="Non modifiable" />}
        </span>
        {help && <span className="block text-xs text-slate-500">{help}</span>}
      </span>
    </label>
  );
}

/** Paramètres › Notifications d'événements et d'alertes : préférences personnelles et historique. */
export function NotificationSettings() {
  const toast = useToast();
  const { data, error } = useFetch<NotificationPrefs>("/notifications/preferences");
  const [prefs, setPrefs] = useState<NotificationPrefs | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (data) setPrefs(data);
  }, [data]);

  const save = async () => {
    if (!prefs) return;
    setBusy(true);
    try {
      const { available_categories: _ignored, ...body } = prefs;
      const r = await api.put<NotificationPrefs>("/notifications/preferences", body);
      setPrefs(r.data);
      toast.setPrefs({ events: r.data.events, duration: r.data.toast_duration });
      notificationsChanged();
      toast.success("Préférences de notification enregistrées.", { event: "enregistrement" });
    } catch (e) {
      toast.error("Impossible d'enregistrer les préférences.", { detail: errMsg(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-5 fit:h-full fit:min-h-0 fit:grid-rows-1">
      <div className="card flex min-w-0 flex-col p-4 xl:col-span-2 fit:min-h-0">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-semibold text-slate-900">
            <SlidersHorizontal size={18} className="text-blue-600" aria-hidden />
            Préférences
          </h2>
          <button type="button" className="btn-primary !py-1.5 text-sm" onClick={save} disabled={!prefs || busy}>
            <Save size={15} aria-hidden />
            Enregistrer
          </button>
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!prefs ? (
          !error && <div className="shimmer h-64 rounded-xl" aria-busy="true" />
        ) : (
          <div
            className="card-scroll space-y-4 fit:-mr-2 fit:pr-2"
            tabIndex={0}
            aria-label="Préférences de notification"
          >
            <Section
              icon={<Zap size={16} className="text-amber-500" aria-hidden />}
              title="A. Notifications d'événements"
              help="Messages de confirmation (toasts) affichés juste après le résultat réel d'une action."
            >
              <div className="grid gap-x-3 sm:grid-cols-2">
                {EVENTS.map(([k, label, help]) => (
                  <Toggle
                    key={k}
                    label={label}
                    help={k === "echec" ? help : undefined}
                    title={help}
                    locked={k === "echec"}
                    checked={k === "echec" ? true : prefs.events[k]}
                    onChange={(v) => setPrefs({ ...prefs, events: { ...prefs.events, [k]: v } })}
                  />
                ))}
              </div>
            </Section>

            <Section
              icon={<BellRing size={16} className="text-blue-600" aria-hidden />}
              title="B. Alertes métier"
              help="Catégories affichées dans la cloche et l'historique. La détection continue dans tous les cas."
            >
              {prefs.available_categories.length === 0 && (
                <p className="text-sm text-slate-500">Aucune catégorie d'alerte n'est accessible à votre rôle.</p>
              )}
              <div className="grid gap-x-3 sm:grid-cols-2">
                {prefs.available_categories.map(({ key, label }) => (
                  <Toggle
                    key={key}
                    label={CATEGORY[key]?.label ?? label}
                    checked={prefs.categories[key]}
                    onChange={(v) => setPrefs({ ...prefs, categories: { ...prefs.categories, [key]: v } })}
                  />
                ))}
              </div>
            </Section>

            <Section
              icon={<span className="h-3 w-3 rounded-full bg-orange-500" aria-hidden />}
              title="C. Priorités des notifications"
              help="Les alertes élevées et critiques restent toujours affichées, quelles que soient les préférences."
            >
              <ul className="flex flex-wrap gap-1.5">
                {PRIORITIES.map((p) => (
                  <li key={p} className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ${PRIORITY[p].badge}`}>
                    {PRIORITY[p].label}
                  </li>
                ))}
              </ul>
            </Section>

            <Section
              icon={<SlidersHorizontal size={16} className="text-slate-500" aria-hidden />}
              title="D. Préférences d'affichage"
              help="Réglages personnels : ils ne modifient ni les règles ni les analyses."
            >
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm font-medium text-slate-700">
                  Afficher à partir de la priorité
                  <select
                    className="input mt-1"
                    value={prefs.min_priority}
                    onChange={(e) => setPrefs({ ...prefs, min_priority: e.target.value as Priority })}
                  >
                    {PRIORITIES.slice(0, 4).map((p) => (
                      <option key={p} value={p}>
                        {PRIORITY[p].label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-sm font-medium text-slate-700">
                  Durée d'affichage des messages
                  <select
                    className="input mt-1"
                    value={prefs.toast_duration}
                    onChange={(e) =>
                      setPrefs({
                        ...prefs,
                        toast_duration: Number(e.target.value) as NotificationPrefs["toast_duration"],
                      })
                    }
                  >
                    <option value={3}>3 secondes</option>
                    <option value={5}>5 secondes</option>
                    <option value={8}>8 secondes</option>
                  </select>
                </label>
              </div>
            </Section>
          </div>
        )}
      </div>

      <div className="card flex min-w-0 flex-col p-4 xl:col-span-3 fit:min-h-0">
        <h2 className="mb-3 flex items-center gap-2 font-semibold text-slate-900">
          <History size={18} className="text-blue-600" aria-hidden />
          Historique des notifications
        </h2>
        <div
          className="card-scroll flex flex-1 flex-col fit:-mr-2 fit:pr-2"
          tabIndex={0}
          aria-label="Historique des notifications"
        >
          <NotificationCenter pageSize={7} />
        </div>
      </div>
    </div>
  );
}
