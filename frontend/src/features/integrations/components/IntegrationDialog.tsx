import { useState, type FormEvent } from "react";
import { CheckCircle2, FlaskConical, Loader2, PlugZap } from "lucide-react";
import { api, errMsg } from "@/shared/api/client";
import { Dialog } from "@/shared/components/Dialog";
import { useToast } from "@/shared/components/toast/useToast";
import type { ToastEvent } from "@/shared/components/toast/toastContext";
import { fmtDate } from "@/shared/utils";
import { useDocTypes } from "@/features/documents/hooks/useDocTypes";
import type { Integration, TransformPreview } from "@/features/integrations/types";
import { MappingPanel } from "@/features/integrations/components/mapping/MappingPanel";

type Tab = "connexion" | "mapping" | "test";

/** Configuration d'une intégration : connexion au système, correspondances, test de transformation. */
export function IntegrationDialog({
  integ,
  docId,
  docName,
  initialTab = "connexion",
  onChanged,
  onClose,
}: {
  integ: Integration;
  docId: string | null;
  docName: string | null;
  initialTab?: Tab;
  onChanged: () => void;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<Tab>(initialTab);
  const tabs: [Tab, string][] = [
    ["connexion", "Connexion"],
    ["mapping", "Correspondances"],
    ["test", "Test de transformation"],
  ];
  return (
    <Dialog title={`Configurer « ${integ.name} » · ${integ.kind_label}`} onClose={onClose} width="max-w-4xl">
      <div className="mb-4 flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
        {tabs.map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? "border-blue-600 text-blue-700" : "border-transparent text-slate-600 hover:text-slate-900"}`}
          >
            {label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "connexion" && <ConnectionPanel integ={integ} onChanged={onChanged} />}
        {tab === "mapping" && <MappingPanel integId={integ.id} onSaved={() => onChanged()} />}
        {tab === "test" && <TestPanel integ={integ} docId={docId} docName={docName} />}
      </div>
    </Dialog>
  );
}

function ConnectionPanel({ integ, onChanged }: { integ: Integration; onChanged: () => void }) {
  const c = integ.connection;
  const erp = integ.kind === "odoo" || integ.kind === "dolibarr";
  const [name, setName] = useState(integ.name);
  const [url, setUrl] = useState(c?.source === "integration" ? (c?.url ?? "") : "");
  const [database, setDatabase] = useState(c?.source === "integration" ? (c?.database ?? "") : "");
  const [login, setLogin] = useState(c?.source === "integration" ? (c?.login ?? "") : "");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const toast = useToast();
  const docTypes = useDocTypes();
  const own = new Set(integ.doc_types_own);
  const sensitiveOk = new Set(integ.sensitive_types);
  const sensitiveAllowed = integ.doc_types.filter((t) => integ.sensitive_known.includes(t));

  // Confirmation par un message bref, affiché seulement après la réponse du serveur
  const run = async (key: string, fn: () => Promise<string>, event?: ToastEvent, failure?: string) => {
    setBusy(key);
    try {
      toast.success(await fn(), { event });
      onChanged();
    } catch (x) {
      toast.error(failure ?? "Impossible d'enregistrer les modifications.", { detail: errMsg(x) });
    } finally {
      setBusy(null);
    }
  };
  const save = (e: FormEvent) => {
    e.preventDefault();
    run(
      "save",
      async () => {
        await api.put(`/integrations/${integ.id}/connection`, {
          name: name.trim(),
          url: url.trim(),
          ...(integ.kind === "odoo" ? { database: database.trim(), login: login.trim() } : {}),
          ...(secret.trim() ? { secret: secret.trim() } : {}),
        });
        setSecret("");
        return "Configuration mise à jour. Testez la connexion avant d'activer l'intégration.";
      },
      "enregistrement",
    );
  };
  const test = () =>
    run(
      "test",
      async () => {
        const r = await api.post<{ ok: boolean; message: string }>(`/integrations/${integ.id}/test`);
        if (!r.data.ok) throw new Error(r.data.message);
        return r.data.message;
      },
      undefined,
      "Échec de connexion. Vérifiez vos informations.",
    );
  const toggle = (body: object, text: string) =>
    run(
      "toggle",
      async () => {
        await api.patch(`/integrations/${integ.id}`, body);
        return text;
      },
      "activation",
    );

  return (
    <div className="space-y-4 text-sm">
      <form onSubmit={save} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="font-medium text-slate-700">Nom de la connexion</span>
            <input
              className="input mt-1"
              value={name}
              onChange={(e) => setName(e.target.value)}
              minLength={2}
              maxLength={80}
              required
            />
          </label>
          <label className="block">
            <span className="font-medium text-slate-700">
              {erp ? `Adresse de ${integ.kind === "odoo" ? "Odoo" : "Dolibarr"}` : "Adresse de réception (POST JSON)"}
            </span>
            <input
              className="input mt-1 font-mono text-xs"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder={
                integ.kind === "odoo"
                  ? "https://monentreprise.odoo.com"
                  : integ.kind === "dolibarr"
                    ? "https://erp.exemple.com"
                    : "https://erp.exemple.com/api/documents"
              }
            />
          </label>
          {integ.kind === "odoo" && (
            <>
              <label className="block">
                <span className="font-medium text-slate-700">Base de données</span>
                <input className="input mt-1" value={database} onChange={(e) => setDatabase(e.target.value)} />
              </label>
              <label className="block">
                <span className="font-medium text-slate-700">Identifiant (utilisateur API)</span>
                <input
                  className="input mt-1"
                  value={login}
                  onChange={(e) => setLogin(e.target.value)}
                  autoComplete="off"
                />
              </label>
            </>
          )}
          {erp && (
            <label className="block sm:col-span-2">
              <span className="font-medium text-slate-700">
                {integ.kind === "odoo" ? "Mot de passe ou clé API" : "Clé API (DOLAPIKEY)"}
              </span>
              <input
                className="input mt-1"
                type="password"
                autoComplete="new-password"
                value={secret}
                onChange={(e) => setSecret(e.target.value)}
                placeholder={
                  c?.has_secret && c.source === "integration" ? "Enregistré (laisser vide pour conserver)" : ""
                }
              />
              <span className="mt-1 block text-xs text-slate-600">
                Chiffré en base, jamais réaffiché ni journalisé.
              </span>
            </label>
          )}
        </div>
        {c?.source === "serveur" && erp && (
          <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
            Sans paramètres propres, la connexion utilise la configuration du serveur
            {c.url ? ` (${c.url})` : " (non renseignée)"}.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <button className="btn-primary" disabled={!!busy}>
            {busy === "save" && <Loader2 size={16} className="animate-spin" aria-hidden />}
            Enregistrer la connexion
          </button>
          <button type="button" className="btn-secondary" disabled={!!busy || !integ.configured} onClick={test}>
            {busy === "test" ? (
              <Loader2 size={16} className="animate-spin" aria-hidden />
            ) : (
              <PlugZap size={16} aria-hidden />
            )}
            Tester la connexion
          </button>
        </div>
      </form>

      {c?.missing.length ? (
        <p className="text-amber-800">À renseigner : {c.missing.join(", ")}.</p>
      ) : (
        c?.last_test_at && (
          <p className="text-xs text-slate-600">
            Dernier test : {fmtDate(c.last_test_at)} · {c.last_test_ok ? "réussi" : `échec (${c.last_test_error})`}
          </p>
        )
      )}

      <div className="space-y-2 border-t border-slate-100 pt-3">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-medium text-slate-700">État :</span>
          {integ.enabled ? (
            <>
              <span className="text-emerald-700">Active</span>
              <button
                type="button"
                className="btn-secondary !py-1.5"
                disabled={!!busy}
                onClick={() => toggle({ enabled: false, auto_send: false }, "Intégration désactivée.")}
              >
                Désactiver
              </button>
            </>
          ) : (
            <>
              <span className="text-slate-600">Inactive</span>
              <button
                type="button"
                className="btn-secondary !py-1.5"
                disabled={!!busy || !integ.configured}
                onClick={() => toggle({ enabled: true }, "Intégration activée.")}
              >
                Activer
              </button>
            </>
          )}
        </div>
        {integ.enabled && (
          <label className="flex items-center gap-2 text-slate-700">
            <input
              type="checkbox"
              checked={integ.auto_send}
              onChange={(e) =>
                toggle(
                  { auto_send: e.target.checked },
                  e.target.checked ? "Envoi automatique activé avec succès." : "Envoi automatique désactivé.",
                )
              }
            />
            Envoyer automatiquement chaque document validé
          </label>
        )}
      </div>

      <fieldset className="space-y-2 border-t border-slate-100 pt-3">
        <legend className="font-medium text-slate-700">Types de documents autorisés</legend>
        <p className="text-xs text-slate-600">
          Seuls ces types peuvent être envoyés, à la main ou automatiquement.
          {integ.doc_types.length === 0 && " Aucun type choisi : aucun envoi possible pour l'instant."}
        </p>
        <div className="grid gap-1 sm:grid-cols-3">
          {docTypes.map(([k, label]) => {
            const fromTemplate = integ.template_doc_type === k;
            return (
              <label key={k} className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={fromTemplate || own.has(k)}
                  disabled={!!busy || fromTemplate}
                  onChange={(e) => {
                    const next = new Set(own);
                    if (e.target.checked) next.add(k);
                    else next.delete(k);
                    toggle({ doc_types: [...next] }, "Types de documents autorisés mis à jour.");
                  }}
                />
                {label}
                {fromTemplate && <span className="text-xs text-slate-500">(modèle associé)</span>}
              </label>
            );
          })}
        </div>
        {sensitiveAllowed.length > 0 && (
          <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 p-2.5">
            <p className="text-xs font-medium text-amber-900">
              Données personnelles ou financières sensibles : bloquées sauf autorisation explicite.
            </p>
            {sensitiveAllowed.map((t) => (
              <label key={t} className="mt-1 flex items-center gap-2 text-xs text-amber-900">
                <input
                  type="checkbox"
                  checked={sensitiveOk.has(t)}
                  disabled={!!busy}
                  onChange={(e) => {
                    const next = new Set(sensitiveOk);
                    if (e.target.checked) next.add(t);
                    else next.delete(t);
                    toggle({ sensitive_types: [...next] }, "Autorisation des données sensibles mise à jour.");
                  }}
                />
                J'autorise la transmission des champs choisis pour : {docTypes.find(([k]) => k === t)?.[1] ?? t}
              </label>
            ))}
          </div>
        )}
      </fieldset>
    </div>
  );
}

function TestPanel({ integ, docId, docName }: { integ: Integration; docId: string | null; docName: string | null }) {
  const [p, setP] = useState<TransformPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async () => {
    setBusy(true);
    setError("");
    try {
      setP((await api.post<TransformPreview>(`/integrations/${integ.id}/preview/${docId}`)).data);
    } catch (x) {
      setError(errMsg(x));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-3 text-sm">
      <p className="text-slate-700">
        Applique le mapping enregistré au document choisi sur la page, sans rien envoyer : valeurs converties, champs
        obligatoires et formats vérifiés.
      </p>
      {docId ? (
        <button type="button" className="btn-primary" disabled={busy} onClick={run}>
          {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <FlaskConical size={16} aria-hidden />}
          Tester avec « {docName} »
        </button>
      ) : (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-amber-900">
          Choisissez d'abord un document validé dans la page.
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
          {error}
        </p>
      )}
      {p && (
        <div className="space-y-3" aria-live="polite">
          {p.ready ? (
            <p className="flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-emerald-800">
              <CheckCircle2 size={16} aria-hidden />
              Données conformes : le document peut être envoyé.
              {!p.mapped && " (Aucun mapping : format standard DocuMind.)"}
            </p>
          ) : (
            <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">
              <p className="font-medium">Envoi impossible en l'état :</p>
              <ul className="mt-1 list-inside list-disc">
                {p.errors.map((e, i) => (
                  <li key={i}>
                    {e.target ? (
                      <>
                        <code>{e.target}</code>
                        {e.source ? (
                          <>
                            {" "}
                            (depuis <code>{e.source}</code>)
                          </>
                        ) : null}{" "}
                        : {e.message}
                      </>
                    ) : (
                      e.message
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {p.payload && (
            <div>
              <p className="mb-1 font-medium text-slate-700">Données qui seraient envoyées</p>
              <pre className="max-h-72 overflow-auto rounded-lg bg-slate-900 p-3 text-xs text-emerald-300">
                {JSON.stringify(p.payload, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
