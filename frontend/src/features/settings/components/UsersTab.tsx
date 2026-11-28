import { useState, type FormEvent } from "react";
import { Download, Pencil, UserX } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { TableLimits } from "@/shared/components/TableLimits";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";
import type { User } from "@/features/auth/types";
import type { Role } from "@/shared/types";
import { limitRows, ROLE_LABELS } from "@/shared/utils";

// Comptes effacés (RGPD) : pseudonyme conservé pour l'historique, plus modifiables
const isAnonymized = (u: User) => u.email.endsWith("@anonyme.invalid");

export default function UsersTab() {
  const { user: me } = useAuth();
  const { data, reload } = useFetch<User[]>("/users");
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role: "operateur" as Role });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const toast = useToast();
  const [showAnon, setShowAnon] = useState(false);
  const anonCount = data?.filter(isAnonymized).length ?? 0;
  const users = data?.filter((u) => showAnon || !isAnonymized(u)) ?? [];
  const [rows, setRows] = useState<number | null>(25);
  const visible = limitRows(users, rows);

  const create = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.post("/users", form);
      setForm({ email: "", full_name: "", password: "", role: "operateur" });
      setMsg(null);
      toast.success("Utilisateur créé avec succès.", { event: "enregistrement" });
      reload();
    } catch (err) {
      setMsg({ ok: false, text: errMsg(err) });
      toast.error("Impossible de créer l'utilisateur.", { detail: errMsg(err) });
    }
  };
  const patch = async (id: string, body: object) => {
    try {
      await api.patch(`/users/${id}`, body);
      toast.success("Utilisateur mis à jour.", { event: "is_active" in body ? "activation" : "modification" });
      reload();
    } catch (err) {
      toast.error("Impossible d'enregistrer les modifications.", { detail: errMsg(err) });
    }
  };
  const [edit, setEdit] = useState<{ id: string; full_name: string; email: string; password: string } | null>(null);
  const saveEdit = async (e: FormEvent) => {
    e.preventDefault();
    if (!edit) return;
    const u = data?.find((x) => x.id === edit.id);
    const body: Record<string, string> = {};
    if (u && edit.full_name !== u.full_name) body.full_name = edit.full_name;
    if (u && edit.email !== u.email) body.email = edit.email;
    if (edit.password) body.password = edit.password;
    if (Object.keys(body).length === 0) {
      setEdit(null);
      return;
    }
    try {
      await api.patch(`/users/${edit.id}`, body);
      setMsg(null);
      toast.success("Utilisateur modifié avec succès.", { event: "modification" });
      setEdit(null);
      reload();
    } catch (err) {
      setMsg({ ok: false, text: errMsg(err) });
      toast.error("Impossible d'enregistrer les modifications.", { detail: errMsg(err) });
    }
  };
  const exportData = async (u: User) => {
    try {
      await downloadBlob(`/users/${u.id}/export`, `rgpd_utilisateur_${u.id}.json`);
      toast.success(`Données de ${u.full_name} exportées.`, { event: "import_export" });
    } catch (err) {
      toast.error("Impossible d'exporter les données.", { detail: errMsg(err) });
    }
  };
  const anonymize = async (u: User) => {
    if (
      !window.confirm(
        `Anonymiser ${u.full_name} (${u.email}) ?\n\nSon nom et son e-mail seront effacés définitivement et le compte ne pourra plus se connecter. L'historique des documents est conservé sous un pseudonyme. Pensez à exporter ses données avant si elles sont demandées.`,
      )
    )
      return;
    try {
      await api.post(`/users/${u.id}/anonymize`);
      toast.success("Compte anonymisé.", { event: "suppression" });
      reload();
    } catch (err) {
      toast.error("Impossible d'anonymiser le compte.", { detail: errMsg(err) });
    }
  };

  return (
    <div className="grid gap-6 xl:grid-cols-3">
      <div className="flex min-w-0 flex-col gap-3 xl:col-span-2">
        <TableLimits rows={rows} onRows={setRows} shown={visible.length} total={data ? users.length : undefined} />
        <div className="card flex flex-1 flex-col overflow-x-auto">
          <div className="flex items-center justify-between gap-2 px-4 pb-2 pt-4">
            <h2 className="font-semibold text-slate-900">Comptes utilisateurs</h2>
            <span className="text-xs text-slate-500">{visible.length} compte(s) affiché(s)</span>
          </div>
          <table className="w-full">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="th">Nom</th>
                <th className="th">E-mail</th>
                <th className="th">Rôle</th>
                <th className="th">Actif</th>
                <th className="th">RGPD</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visible.map((u) => {
                const anon = isAnonymized(u);
                return (
                  <tr key={u.id} className={anon ? "text-slate-400" : ""}>
                    <td className="td font-medium">{u.full_name}</td>
                    <td className="td text-slate-500">{u.email}</td>
                    <td className="td">
                      <select
                        className="input !py-1"
                        value={u.role}
                        disabled={anon}
                        aria-label={`Rôle de ${u.full_name}`}
                        onChange={(e) => patch(u.id, { role: e.target.value })}
                      >
                        {Object.entries(ROLE_LABELS).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="td">
                      <input
                        type="checkbox"
                        checked={u.is_active}
                        disabled={anon}
                        aria-label={`${u.full_name} actif`}
                        onChange={(e) => patch(u.id, { is_active: e.target.checked })}
                      />
                    </td>
                    <td className="td">
                      <div className="flex gap-1">
                        {!anon && (
                          <button
                            type="button"
                            className="btn-secondary !px-2 !py-1 text-xs"
                            title="Modifier (nom, e-mail, mot de passe)"
                            aria-label={`Modifier ${u.full_name}`}
                            onClick={() => setEdit({ id: u.id, full_name: u.full_name, email: u.email, password: "" })}
                          >
                            <Pencil size={14} />
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-secondary !px-2 !py-1 text-xs"
                          title="Exporter ses données personnelles (JSON)"
                          aria-label={`Exporter les données de ${u.full_name}`}
                          onClick={() => exportData(u)}
                        >
                          <Download size={14} />
                        </button>
                        {!anon && u.id !== me?.id && (
                          <button
                            type="button"
                            className="btn-secondary !px-2 !py-1 text-xs text-red-600"
                            title="Anonymiser (droit à l'effacement)"
                            aria-label={`Anonymiser ${u.full_name}`}
                            onClick={() => anonymize(u)}
                          >
                            <UserX size={14} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {anonCount > 0 && (
            <div className="mt-auto border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
              <button type="button" className="text-blue-600 hover:underline" onClick={() => setShowAnon(!showAnon)}>
                {showAnon ? "Masquer" : "Afficher"} les comptes anonymisés ({anonCount})
              </button>
              {showAnon && (
                <span> — conservés sous pseudonyme pour l'historique des documents et le journal d'audit.</span>
              )}
            </div>
          )}
        </div>
      </div>

      {edit ? (
        <form onSubmit={saveEdit} className="card flex flex-col gap-3 p-4">
          <h2 className="font-semibold text-slate-900">Modifier l'utilisateur</h2>
          <p className="text-xs text-slate-500">
            Pour corriger les informations de la même personne. Pour quelqu'un d'autre, créez un nouveau compte :
            l'historique doit rester attribué à la bonne personne.
          </p>
          <label className="block text-xs text-slate-600">
            Nom complet
            <input
              className="input mt-1"
              required
              minLength={2}
              maxLength={150}
              value={edit.full_name}
              onChange={(e) => setEdit({ ...edit, full_name: e.target.value })}
            />
          </label>
          <label className="block text-xs text-slate-600">
            E-mail
            <input
              className="input mt-1"
              type="email"
              required
              value={edit.email}
              onChange={(e) => setEdit({ ...edit, email: e.target.value })}
            />
          </label>
          <label className="block text-xs text-slate-600">
            Nouveau mot de passe (vide = inchangé)
            <input
              className="input mt-1"
              type="password"
              maxLength={72}
              autoComplete="new-password"
              value={edit.password}
              onChange={(e) => setEdit({ ...edit, password: e.target.value })}
            />
          </label>
          <div className="mt-auto flex gap-2">
            <button className="btn-primary flex-1">Enregistrer</button>
            <button type="button" className="btn-secondary" onClick={() => setEdit(null)}>
              Annuler
            </button>
          </div>
          {msg && <p className={`text-xs ${msg.ok ? "text-emerald-600" : "text-red-600"}`}>{msg.text}</p>}
        </form>
      ) : (
        <form onSubmit={create} className="card flex flex-col gap-3 p-4">
          <h2 className="font-semibold text-slate-900">Nouvel utilisateur</h2>
          <label className="block text-sm font-medium text-slate-700">
            Nom complet
            <input
              className="input mt-1"
              autoComplete="name"
              required
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            E-mail
            <input
              className="input mt-1"
              type="email"
              autoComplete="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
            />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Mot de passe
            <input
              className="input mt-1"
              type="password"
              autoComplete="new-password"
              maxLength={72}
              required
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              aria-describedby="mdp-aide"
            />
            <span id="mdp-aide" className="mt-1 block text-xs font-normal text-slate-500">
              3 types de caractères : minuscules, majuscules, chiffres ou symboles.
            </span>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Rôle
            <select
              className="input mt-1"
              value={form.role}
              onChange={(e) => setForm({ ...form, role: e.target.value as Role })}
            >
              {Object.entries(ROLE_LABELS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <button className="btn-primary mt-auto w-full">Créer</button>
          {msg && <p className={`text-xs ${msg.ok ? "text-emerald-600" : "text-red-600"}`}>{msg.text}</p>}
        </form>
      )}
    </div>
  );
}
