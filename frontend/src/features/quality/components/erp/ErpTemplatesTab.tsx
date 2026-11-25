import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Copy, Info, Loader2, Plus, RotateCcw, Save, Trash2, Undo2 } from "lucide-react";
import { api, errDetail, errMsg } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useFetch } from "@/shared/hooks/useFetch";
import { typeLabel } from "@/shared/utils";
import type { ErpTemplate, ErpTemplatesData, MappingRow } from "@/features/integrations/types";
import { Messages, RowsEditor } from "@/features/integrations/components/mapping/RowsEditor";
import { StatusPill } from "@/features/quality/components/integrity/ui";
import { fmtTs } from "@/features/quality/components/integrity/format";
import { NewTemplateDialog } from "@/features/quality/components/erp/NewTemplateDialog";

const ERP_COLORS: Record<string, string> = {
  odoo: "bg-violet-100 text-violet-800",
  dolibarr: "bg-sky-100 text-sky-800",
  generique: "bg-slate-100 text-slate-700",
};

/** Modèles ERP : source unique des correspondances réutilisables par les intégrations. */
export function ErpTemplatesTab({ admin }: { admin: boolean }) {
  const { data, error, reload } = useFetch<ErpTemplatesData>("/quality/erp-templates");
  const [selected, setSelected] = useState<string | null>(null);
  const [rows, setRows] = useState<MappingRow[]>([]);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [errors, setErrors] = useState<string[]>([]);
  const [creating, setCreating] = useState<null | { copyFrom?: ErpTemplate }>(null);
  const [confirm, setConfirm] = useState<"reset" | "delete" | null>(null);

  const tpl = data?.templates.find((t) => t.id === selected) ?? data?.templates[0];
  useEffect(() => {
    if (tpl) {
      setRows(tpl.rows);
      setDescription(tpl.description ?? "");
      setErrors([]);
    }
  }, [tpl?.id, tpl?.version, tpl?.description]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = useMemo(
    () => !!tpl && (JSON.stringify(rows) !== JSON.stringify(tpl.rows) || description !== (tpl.description ?? "")),
    [rows, description, tpl],
  );
  const erp = data?.erps.find((e) => e.id === tpl?.erp);

  if (error && !data)
    return (
      <p role="alert" className="card p-4 text-sm text-red-800">
        {error}
      </p>
    );
  if (!data || !tpl) return <div className="shimmer h-64 rounded-xl" aria-label="Chargement" />;

  const choose = (id: string) => {
    if (dirty && !window.confirm("Des modifications ne sont pas enregistrées. Les abandonner ?")) return;
    setSelected(id);
    setNotice(null);
  };
  const save = async () => {
    setBusy(true);
    setErrors([]);
    try {
      const r = await api.put<ErpTemplate>(`/quality/erp-templates/${tpl.id}`, { rows, description });
      await reload();
      const users = r.data.integrations.length;
      setNotice({
        ok: true,
        text:
          `Modèle enregistré (version ${r.data.version}).` +
          (users ? ` ${users} intégration(s) l'utilisent : elles verront qu'une actualisation est disponible.` : ""),
      });
    } catch (x) {
      const d = errDetail(x);
      setErrors(d.errors);
      setNotice({ ok: false, text: d.message });
    } finally {
      setBusy(false);
    }
  };

  const outdated = tpl.integrations.filter((i) => (i.version ?? 0) < tpl.version);
  return (
    <div className="space-y-5">
      <section className="flex flex-col gap-3 rounded-2xl border border-blue-100 bg-blue-50/60 p-4 text-sm text-slate-700 sm:flex-row sm:items-start">
        <Info size={20} className="mt-0.5 shrink-0 text-blue-700" aria-hidden />
        <p>
          Un modèle ERP décrit comment les champs extraits par DocuMind alimentent les champs d'un logiciel (Odoo,
          Dolibarr ou format JSON). Il sert de base aux connexions de{" "}
          <Link to="/integrations" className="font-medium text-blue-700 hover:underline">
            Données & intégrations
          </Link>
          , qui en copient les correspondances et peuvent les adapter. Modifier un modèle ne modifie jamais une
          intégration : elle est prévenue et l'actualisation se fait à la demande.
        </p>
      </section>

      {notice && (
        <div
          role={notice.ok ? "status" : "alert"}
          className={`flex items-start justify-between gap-3 rounded-xl px-4 py-2.5 text-sm ${notice.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
        >
          <span>{notice.text}</span>
          <button type="button" className="text-xs underline" onClick={() => setNotice(null)}>
            Masquer
          </button>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[18rem_minmax(0,1fr)]">
        {/* Liste des modèles */}
        <nav className="card h-fit p-3" aria-label="Modèles ERP">
          <div className="mb-2 flex items-center justify-between px-1">
            <h3 className="font-semibold text-slate-900">Modèles</h3>
            {admin && (
              <button type="button" className="btn-primary !px-2.5 !py-1.5 text-xs" onClick={() => setCreating({})}>
                <Plus size={14} aria-hidden />
                Nouveau
              </button>
            )}
          </div>
          <ul className="space-y-1.5">
            {data.templates.map((t) => (
              <li key={t.id}>
                <button
                  type="button"
                  onClick={() => choose(t.id)}
                  aria-current={t.id === tpl.id}
                  className={`w-full rounded-xl border px-3 py-2.5 text-left transition ${t.id === tpl.id ? "border-blue-500 bg-blue-50/70" : "border-transparent hover:bg-slate-50"}`}
                >
                  <span className="flex items-center gap-2">
                    <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${ERP_COLORS[t.erp]}`}>
                      {t.erp_label}
                    </span>
                    {t.errors.length > 0 ? (
                      <AlertTriangle size={14} className="text-amber-600" aria-label="À compléter" />
                    ) : (
                      <CheckCircle2 size={14} className="text-emerald-600" aria-label="Valide" />
                    )}
                  </span>
                  <span className="mt-1 block text-sm font-medium text-slate-900">{t.name}</span>
                  <span className="text-xs text-slate-600">
                    v{t.version} · {t.integrations.length} intégration{t.integrations.length > 1 ? "s" : ""}
                    {t.builtin ? (t.modified ? " · fourni, personnalisé" : " · fourni") : " · personnalisé"}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        {/* Modèle sélectionné */}
        <section className="card min-w-0 p-5" aria-labelledby="tpl-title">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="flex flex-wrap items-center gap-2 text-sm">
                <span className={`rounded-md px-2 py-0.5 text-xs font-semibold ${ERP_COLORS[tpl.erp]}`}>
                  {tpl.erp_label}
                </span>
                <span className="text-slate-600">{tpl.object}</span>
              </p>
              <h3 id="tpl-title" className="mt-1 text-lg font-semibold text-slate-900">
                {tpl.name}
              </h3>
              <p className="text-xs text-slate-600">
                Type de document : {typeLabel(tpl.doc_type)} · version {tpl.version} · modifié le{" "}
                {fmtTs(tpl.updated_at)}
                {tpl.updated_by ? ` par ${tpl.updated_by}` : ""}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {dirty ? (
                <StatusPill tone="warn">Modifications non enregistrées</StatusPill>
              ) : tpl.errors.length ? (
                <StatusPill tone="warn">À compléter</StatusPill>
              ) : (
                <StatusPill tone="ok">Valide, utilisable</StatusPill>
              )}
            </div>
          </div>

          <label className="mt-4 block text-sm">
            <span className="font-medium text-slate-700">Description</span>
            <textarea
              className="input mt-1 min-h-16"
              value={description}
              maxLength={1000}
              readOnly={!admin}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>

          <h4 className="mb-2 mt-4 font-semibold text-slate-900">Correspondances</h4>
          <RowsEditor
            rows={rows}
            onChange={setRows}
            fields={erp?.fields ?? []}
            sources={data.sources[tpl.doc_type] ?? []}
            types={data.types}
            readOnly={!admin}
          />
          {erp?.id !== "generique" && (
            <p className="mt-2 text-xs text-slate-600">
              Champs « line.* » : ligne de facture créée par le connecteur ; « control.* » : valeur comparée au total
              calculé par l'ERP, jamais écrite. Les totaux HT/TVA/TTC sont calculés par l'ERP à partir de la ligne.
            </p>
          )}
          <div className="mt-3">
            <Messages errors={errors.length ? errors : dirty ? [] : tpl.errors} warnings={dirty ? [] : tpl.warnings} />
          </div>

          {tpl.integrations.length > 0 && (
            <div className="mt-4 rounded-xl bg-slate-50 p-3 text-sm">
              <p className="font-medium text-slate-800">Utilisé par</p>
              <ul className="mt-1 space-y-0.5">
                {tpl.integrations.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center gap-2">
                    <span>{i.name}</span>
                    {(i.version ?? 0) < tpl.version ? (
                      <span className="text-xs text-amber-800">
                        copie de la version {i.version} : actualisation disponible
                      </span>
                    ) : (
                      <span className="text-xs text-emerald-700">à jour</span>
                    )}
                  </li>
                ))}
              </ul>
              {outdated.length > 0 && (
                <p className="mt-1 text-xs text-slate-600">
                  L'actualisation se fait dans{" "}
                  <Link to="/integrations" className="text-blue-700 hover:underline">
                    Données & intégrations
                  </Link>{" "}
                  (Configurer › Correspondances).
                </p>
              )}
            </div>
          )}

          {admin && (
            <div className="mt-5 flex flex-wrap justify-between gap-2 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-secondary" onClick={() => setCreating({ copyFrom: tpl })}>
                  <Copy size={16} aria-hidden />
                  Dupliquer
                </button>
                {tpl.builtin ? (
                  <button
                    type="button"
                    className="btn-secondary"
                    disabled={!tpl.modified}
                    onClick={() => setConfirm("reset")}
                  >
                    <RotateCcw size={16} aria-hidden />
                    Réinitialiser
                  </button>
                ) : (
                  <button type="button" className="btn-secondary text-red-700" onClick={() => setConfirm("delete")}>
                    <Trash2 size={16} aria-hidden />
                    Supprimer
                  </button>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={!dirty || busy}
                  onClick={() => {
                    setRows(tpl.rows);
                    setDescription(tpl.description ?? "");
                    setErrors([]);
                  }}
                >
                  <Undo2 size={16} aria-hidden />
                  Annuler les modifications
                </button>
                <button type="button" className="btn-primary" disabled={!dirty || busy} onClick={save}>
                  {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Save size={16} aria-hidden />}
                  Valider et enregistrer
                </button>
              </div>
            </div>
          )}
        </section>
      </div>

      {creating && (
        <NewTemplateDialog
          data={data}
          copyFrom={creating.copyFrom}
          onCreated={async (t) => {
            setCreating(null);
            await reload();
            setSelected(t.id);
            setNotice({ ok: true, text: `Modèle « ${t.name} » créé.` });
          }}
          onClose={() => setCreating(null)}
        />
      )}
      {confirm && (
        <ConfirmDialog
          title={confirm === "reset" ? "Réinitialiser le modèle" : "Supprimer le modèle"}
          message={
            confirm === "reset"
              ? "Les correspondances reviendront aux valeurs fournies par DocuMind (nouvelle version). Les intégrations qui l'utilisent ne sont pas modifiées : elles seront prévenues."
              : `Le modèle « ${tpl.name} » sera supprimé. Impossible s'il est encore utilisé par une intégration.`
          }
          confirmLabel={confirm === "reset" ? "Réinitialiser" : "Supprimer"}
          onConfirm={async () => {
            try {
              if (confirm === "reset") await api.post(`/quality/erp-templates/${tpl.id}/reset`);
              else await api.delete(`/quality/erp-templates/${tpl.id}`);
              if (confirm === "delete") setSelected(null);
              await reload();
              setNotice({ ok: true, text: confirm === "reset" ? "Modèle réinitialisé." : "Modèle supprimé." });
            } catch (x) {
              setNotice({ ok: false, text: errMsg(x) });
            }
          }}
          onClose={() => setConfirm(null)}
        />
      )}
    </div>
  );
}
