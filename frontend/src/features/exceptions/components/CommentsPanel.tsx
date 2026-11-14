import { useState } from "react";
import { AlertOctagon, MessageSquare, Send, UserCheck } from "lucide-react";
import { useAuth } from "@/features/auth/useAuth";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import type { DocumentDetail } from "@/features/documents/types";
import type { Assignee } from "@/features/exceptions/types";
import { fmtDate } from "@/shared/utils";

const KIND_STYLE: Record<string, string> = {
  escalade: "border-red-300 bg-red-50",
  fin_escalade: "border-emerald-300 bg-emerald-50",
  assignation: "border-blue-200 bg-blue-50",
  commentaire: "border-slate-200 bg-white",
};

export default function CommentsPanel({ doc, onChange }: { doc: DocumentDetail; onChange: () => void }) {
  const { user } = useAuth();
  const canWrite = user?.role !== "auditeur";
  const isSup = user?.role === "superviseur" || user?.role === "admin";
  const closed = ["valide", "integre", "rejete"].includes(doc.status);
  const { data: people } = useFetch<Assignee[]>(isSup ? "/exceptions/assignees" : null);
  const [text, setText] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const call = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr("");
    try {
      await fn();
      onChange();
    } catch (e) {
      setErr(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  const send = () =>
    text.trim() &&
    call(async () => {
      await api.post(`/documents/${doc.id}/comments`, { text });
      setText("");
    });
  const escalate = () => {
    const reason = window.prompt("Motif de l'escalade ?");
    if (reason !== null) call(() => api.post(`/documents/${doc.id}/escalate`, { reason, escalate: true }));
  };

  return (
    <div className="space-y-4">
      {canWrite && !closed && (
        <div className="flex flex-wrap items-center gap-2">
          {isSup ? (
            <select
              className="input !w-auto"
              value={doc.assigned_to ?? ""}
              disabled={busy}
              onChange={(e) => call(() => api.post(`/documents/${doc.id}/assign`, { user_id: e.target.value || null }))}
            >
              <option value="">Non assigné</option>
              {people?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.full_name}
                </option>
              ))}
            </select>
          ) : (
            <button
              className="btn-secondary"
              disabled={busy}
              onClick={() =>
                call(() =>
                  api.post(`/documents/${doc.id}/assign`, { user_id: doc.assigned_to === user?.id ? null : user?.id }),
                )
              }
            >
              <UserCheck size={16} />
              {doc.assigned_to === user?.id ? "Me désassigner" : "Me l'assigner"}
            </button>
          )}
          {doc.escalated ? (
            isSup && (
              <button
                className="btn-success"
                disabled={busy}
                onClick={() => call(() => api.post(`/documents/${doc.id}/escalate`, { escalate: false }))}
              >
                Lever l'escalade
              </button>
            )
          ) : (
            <button className="btn-danger" disabled={busy} onClick={escalate}>
              <AlertOctagon size={16} />
              Escalader
            </button>
          )}
        </div>
      )}
      {err && <p className="animate-fade rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{err}</p>}

      <ul className="stagger space-y-2">
        {doc.comments.length === 0 && <li className="text-sm text-slate-500">Aucun échange pour ce document.</li>}
        {doc.comments.map((c) => (
          <li key={c.id} className={`rounded-lg border p-3 text-sm ${KIND_STYLE[c.kind] ?? KIND_STYLE.commentaire}`}>
            <p className="break-words text-slate-800" dir="auto">
              {c.text}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              {c.user_name} · {fmtDate(c.created_at)}
            </p>
          </li>
        ))}
      </ul>

      {canWrite && (
        <div className="flex gap-2">
          <textarea
            className="input min-h-[44px] flex-1"
            rows={2}
            dir="auto"
            maxLength={1000}
            placeholder="Ajouter un commentaire…"
            aria-label="Commentaire"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <button className="btn-primary self-end" disabled={busy || !text.trim()} onClick={send} aria-label="Envoyer">
            <Send size={16} />
            <span className="hidden sm:inline">Envoyer</span>
          </button>
        </div>
      )}
      {!canWrite && (
        <p className="flex items-center gap-1 text-xs text-slate-400">
          <MessageSquare size={12} />
          Lecture seule (auditeur)
        </p>
      )}
    </div>
  );
}
