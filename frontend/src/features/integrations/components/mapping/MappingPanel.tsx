import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Download, Loader2, RefreshCw, Save, Undo2 } from "lucide-react";
import { api, errDetail } from "@/shared/api/client";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { useToast } from "@/shared/components/toast/useToast";
import { fmtDate } from "@/shared/utils";
import type { IntegrationMapping, MappingRow } from "@/features/integrations/types";
import { Messages, RowsEditor } from "@/features/integrations/components/mapping/RowsEditor";

const same = (a: MappingRow[], b: MappingRow[]) => JSON.stringify(a) === JSON.stringify(b);

/** Correspondances d'une intégration : modèle de départ, adaptations propres, actualisation explicite. */
export function MappingPanel({ integId, onSaved }: { integId: string; onSaved: (message: string) => void }) {
  const toast = useToast();
  const [m, setM] = useState<IntegrationMapping | null>(null);
  const [rows, setRows] = useState<MappingRow[]>([]);
  const [choice, setChoice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [result, setResult] = useState<{ ok: boolean; text: string; errors: string[]; warnings: string[] } | null>(
    null,
  );
  const [confirm, setConfirm] = useState<null | { templateId: string; refresh: boolean }>(null);

  const load = async () => {
    try {
      const r = await api.get<IntegrationMapping>(`/integrations/${integId}/mapping`);
      setM(r.data);
      setRows(r.data.rows);
      setChoice(r.data.integration.template?.id ?? r.data.templates[0]?.id ?? "");
    } catch (x) {
      setLoadError(errDetail(x).message);
    }
  };
  useEffect(() => {
    load();
  }, [integId]); // eslint-disable-line react-hooks/exhaustive-deps

  const dirty = useMemo(() => !!m && !same(rows, m.rows), [rows, m]);
  if (loadError)
    return (
      <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
        {loadError}
      </p>
    );
  if (!m) return <Loader2 className="mx-auto animate-spin text-slate-500" aria-label="Chargement" />;

  const integ = m.integration;
  const chosen = m.templates.find((t) => t.id === choice);
  const applyTemplate = async (templateId: string, refresh: boolean) => {
    setBusy(true);
    try {
      const r = await api.post<{ warnings: string[] }>(`/integrations/${integId}/mapping/from-template`, {
        template_id: templateId,
      });
      await load();
      const text = refresh
        ? "Correspondances actualisées depuis le modèle."
        : "Correspondances du modèle chargées et enregistrées.";
      toast.success(text, { event: "enregistrement" });
      setResult(r.data.warnings.length ? { ok: true, text, errors: [], warnings: r.data.warnings } : null);
      onSaved(text);
    } catch (x) {
      const d = errDetail(x);
      toast.error("Impossible d'enregistrer les modifications.", { detail: d.message });
      setResult(d.errors.length ? { ok: false, text: d.message, errors: d.errors, warnings: [] } : null);
    } finally {
      setBusy(false);
    }
  };
  const askApply = (templateId: string, refresh: boolean) => {
    if (m.rows.length === 0) applyTemplate(templateId, refresh);
    else setConfirm({ templateId, refresh });
  };
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.put<{ warnings: string[] }>(`/integrations/${integId}/mapping`, { rows });
      await load();
      toast.success("Mapping enregistré avec succès.", {
        event: "enregistrement",
        detail: "Le modèle d'origine n'est pas modifié.",
      });
      setResult(
        r.data.warnings.length
          ? {
              ok: true,
              text: "Mapping enregistré, avec des points d'attention.",
              errors: [],
              warnings: r.data.warnings,
            }
          : null,
      );
      onSaved("Correspondances enregistrées.");
    } catch (x) {
      const d = errDetail(x);
      toast.error("Impossible d'enregistrer les modifications.", { detail: d.message });
      setResult(d.errors.length ? { ok: false, text: d.message, errors: d.errors, warnings: [] } : null);
    } finally {
      setBusy(false);
    }
  };
  // Écarts entre le modèle tel que copié et sa version actuelle (champs ajoutés, retirés ou modifiés)
  const changes = (() => {
    if (!integ.outdated || !m.template_rows || !m.base_rows) return 0;
    const before = new Map(m.base_rows.map((r) => [r.target, JSON.stringify(r)]));
    const after = new Map(m.template_rows.map((r) => [r.target, JSON.stringify(r)]));
    const targets = new Set([...before.keys(), ...after.keys()]);
    return [...targets].filter((t) => before.get(t) !== after.get(t)).length;
  })();

  return (
    <div className="space-y-4 text-sm">
      {/* Modèle utilisé */}
      <div className="rounded-xl border border-slate-200 p-3">
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-0 flex-1">
            <span className="font-medium text-slate-700">Modèle ERP</span>
            <select className="input mt-1" value={choice} onChange={(e) => setChoice(e.target.value)}>
              {m.templates.length === 0 && <option value="">Aucun modèle compatible</option>}
              {m.templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} (version {t.version})
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="btn-secondary"
            disabled={
              !chosen || busy || (integ.template?.id === choice && !integ.outdated && same(m.rows, chosen.rows))
            }
            onClick={() => chosen && askApply(chosen.id, false)}
          >
            <Download size={16} aria-hidden />
            Charger ce modèle
          </button>
        </div>
        <p className="mt-2 text-xs text-slate-600">
          {integ.template ? (
            <>
              Basé sur « {integ.template.name} », copie de la version {integ.template_version}. Dernière modification du
              mapping : {integ.mapping_updated_at ? fmtDate(integ.mapping_updated_at) : "—"}
              {integ.mapping_updated_by ? ` par ${integ.mapping_updated_by}` : ""}.
            </>
          ) : (
            "Aucun modèle associé : chargez un modèle pour partir de correspondances validées."
          )}{" "}
          Les modèles se gèrent dans{" "}
          <Link to="/quality" className="text-blue-700 hover:underline">
            Qualité & conformité › Modèles ERP
          </Link>
          .
        </p>
      </div>

      {integ.outdated && integ.template && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-amber-900"
          role="status"
        >
          <span className="flex items-start gap-2">
            <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
            Le modèle « {integ.template.name} » a été modifié (version {integ.template.version}) depuis la copie
            utilisée ici (version {integ.template_version}) : {changes} correspondance(s) modifiée(s) dans le modèle.
            Vos adaptations sont conservées tant que vous n'actualisez pas.
          </span>
          <button
            type="button"
            className="btn-secondary"
            disabled={busy}
            onClick={() => askApply(integ.template!.id, true)}
          >
            <RefreshCw size={16} aria-hidden />
            Actualiser depuis le modèle
          </button>
        </div>
      )}

      <div>
        <h4 className="mb-2 font-semibold text-slate-900">Correspondances de cette intégration</h4>
        <RowsEditor
          rows={rows}
          onChange={setRows}
          fields={m.fields}
          sources={m.sources}
          types={m.types}
          base={m.base_rows}
        />
        <p className="mt-2 text-xs text-slate-600">
          « Adapté » : différent du modèle. Les champs proposés sont ceux du type de document et ceux réellement
          extraits des documents validés.
        </p>
      </div>

      {result ? (
        <div className="space-y-2">
          <p
            role={result.ok ? "status" : "alert"}
            className={`rounded-lg px-3 py-2 ${result.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
          >
            {result.text}
          </p>
          <Messages errors={result.errors} warnings={result.warnings} />
        </div>
      ) : (
        !dirty && <Messages errors={m.errors} warnings={m.warnings} />
      )}

      <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
        <button
          type="button"
          className="btn-secondary"
          disabled={!dirty || busy}
          onClick={() => {
            setRows(m.rows);
            setResult(null);
          }}
        >
          <Undo2 size={16} aria-hidden />
          Annuler les modifications
        </button>
        <button type="button" className="btn-primary" disabled={!dirty || busy} onClick={save}>
          {busy ? <Loader2 size={16} className="animate-spin" aria-hidden /> : <Save size={16} aria-hidden />}
          Enregistrer pour cette intégration
        </button>
      </div>

      {confirm && (
        <ConfirmDialog
          title={confirm.refresh ? "Actualiser depuis le modèle" : "Charger le modèle"}
          message={
            confirm.refresh
              ? "Les correspondances de cette intégration seront remplacées par celles de la dernière version du modèle. Les adaptations propres à cette intégration seront perdues."
              : "Les correspondances actuelles de cette intégration seront remplacées par celles du modèle choisi."
          }
          confirmLabel={confirm.refresh ? "Actualiser" : "Remplacer"}
          onConfirm={() => applyTemplate(confirm.templateId, confirm.refresh)}
          onClose={() => setConfirm(null)}
        />
      )}
    </div>
  );
}
