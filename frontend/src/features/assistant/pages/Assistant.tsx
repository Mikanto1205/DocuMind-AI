import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import axios from "axios";
import {
  Archive,
  ArchiveRestore,
  Calculator,
  Check,
  Copy,
  FileDown,
  FileText,
  History,
  Lock,
  MessagesSquare,
  PanelRight,
  Paperclip,
  Pencil,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  Share2,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { api, downloadBlob, errMsg } from "@/shared/api/client";
import { useFetch } from "@/shared/hooks/useFetch";
import { ActionMenu } from "@/shared/components/ActionMenu";
import { AttachDialog } from "@/features/assistant/components/AttachDialog";
import { ContextPanel } from "@/features/assistant/components/ContextPanel";
import { ConversationList } from "@/features/assistant/components/ConversationList";
import { ConfirmDialog, RenameDialog } from "@/shared/components/Dialog";
import { Markdown } from "@/features/assistant/components/Markdown";
import { AnswerBlocks } from "@/features/assistant/components/AnswerBlocks";
import { useConversations, type ListFilters } from "@/features/assistant/hooks/useConversations";
import type {
  AssistantCapabilities,
  ChatAnswer,
  ChatMessage,
  ConversationDetail,
  ConversationSummary,
} from "@/features/assistant/types";
import { activityLabel, answerOrigin, conversationText, copyText, fullDate } from "@/features/assistant/utils";
import type { Uuid } from "@/shared/types";
import { fmtNum, typeLabel } from "@/shared/utils";

/** Exemples couvrant les six catégories de questions (l'assistant choisit seul la méthode de recherche). */
const SUGGESTIONS: { category: string; question: string }[] = [
  {
    category: "Rechercher une information",
    question: "Quelles sont les conditions de paiement prévues dans les contrats ?",
  },
  { category: "Trouver un document", question: "Affiche les factures émises ce mois-ci" },
  { category: "Lire une valeur précise", question: "Quel est le montant TTC de la facture FAC-2026-001 ?" },
  { category: "Calculer", question: "Quel est le montant total des factures impayées ?" },
  { category: "Comparer", question: "Quels fournisseurs proposent les délais de paiement les plus longs ?" },
  { category: "Résumer", question: "Résume le contrat joint à la conversation" },
];
const ASK_TIMEOUT = 90_000;

type Target = Pick<ConversationSummary, "id" | "title">;

/** Message d'erreur lisible, y compris pour un délai dépassé ou une coupure réseau. */
function askError(e: unknown) {
  if (axios.isAxiosError(e)) {
    if (e.code === "ECONNABORTED")
      return "L'assistant n'a pas répondu à temps. Votre question n'a pas été enregistrée : réessayez.";
    if (!e.response) return "Connexion au serveur impossible. Vérifiez votre réseau, puis réessayez.";
  }
  return errMsg(e);
}

function useDebounced<T>(value: T, ms: number) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        if (await copyText(text)) {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        }
      }}
      className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
    >
      {done ? <Check size={12} /> : <Copy size={12} />}
      {done ? "Copié" : "Copier"}
    </button>
  );
}

export default function Assistant() {
  const [params, setParams] = useSearchParams();
  const current = (params.get("c") as Uuid | null) ?? null;

  // ─── Historique ───
  const [filters, setFilters] = useState<ListFilters>({
    status: "toutes",
    search: "",
    period: "all",
    start: "",
    end: "",
  });
  const search = useDebounced(filters.search, 300);
  const listFilters = useMemo(() => ({ ...filters, search }), [filters, search]);
  const list = useConversations(listFilters);

  // ─── Conversation ouverte ───
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [loadingConv, setLoadingConv] = useState(false);
  const caps = useFetch<AssistantCapabilities>("/assistant/capabilities");
  const [busy, setBusy] = useState<"ask" | "regenerate" | null>(null);
  const [q, setQ] = useState("");
  const shown = useRef<Uuid | null>(current); // conversation affichée : une réponse tardive d'une autre est ignorée

  // ─── Interface ───
  const [showList, setShowList] = useState(false);
  const [showContext, setShowContext] = useState(false);
  const [toast, setToast] = useState<{ text: string; error?: boolean } | null>(null);
  const [renaming, setRenaming] = useState<Target | null>(null);
  const [deleting, setDeleting] = useState<Target | null>(null);
  const [attaching, setAttaching] = useState(false);
  const [exporting, setExporting] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);

  const notify = useCallback((text: string, error = false) => {
    setToast({ text, error });
    setTimeout(() => setToast((t) => (t?.text === text ? null : t)), 3500);
  }, []);

  const select = useCallback(
    (id: Uuid | null) => {
      setParams(id ? { c: id } : {});
      setShowList(false);
    },
    [setParams],
  );

  const loadDetail = useCallback(
    async (id: Uuid, quiet = false) => {
      if (!quiet) setLoadingConv(true);
      try {
        const r = await api.get<ConversationDetail>(`/assistant/conversations/${id}`);
        if (shown.current !== id) return;
        setDetail(r.data);
        setMsgs(r.data.messages);
      } catch (e) {
        if (shown.current !== id) return;
        setDetail(null);
        setMsgs([]);
        notify(errMsg(e), true);
      } finally {
        if (shown.current === id) setLoadingConv(false);
      }
    },
    [notify],
  );

  // Conversation choisie (clic, lien direct, actualisation, retour arrière)
  useEffect(() => {
    shown.current = current;
    if (!current) {
      setDetail(null);
      setMsgs([]);
      setLoadingConv(false);
      return;
    }
    if (detail?.id !== current) loadDetail(current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, loadDetail]);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs, busy]);

  const readOnly = !!detail && !detail.owner;

  // ─── Échanges ───
  const ask = async (text: string, retry = false) => {
    const question = text.trim();
    if (question.length < 3 || busy || readOnly) return;
    const target = current;
    setMsgs((m) => [
      ...(retry ? m.slice(0, -2) : m),
      { role: "user", text: question, created_at: new Date().toISOString() },
    ]);
    setQ("");
    setBusy("ask");
    try {
      const r = await api.post<ChatAnswer>(
        "/assistant/ask",
        { question, conversation_id: target },
        { timeout: ASK_TIMEOUT },
      );
      const id = r.data.conversation.id;
      if (!target) {
        shown.current = id;
        setParams({ c: id });
      } else if (shown.current !== target) return;
      await loadDetail(id, true); // état enregistré : messages, documents associés, compteurs
      list.refresh();
    } catch (e) {
      if (shown.current === target) setMsgs((m) => [...m, { role: "ai", text: askError(e), failed: true }]);
    } finally {
      setBusy(null);
      input.current?.focus();
    }
  };

  const regenerate = async () => {
    if (!detail || busy) return;
    const id = detail.id;
    setBusy("regenerate");
    try {
      await api.post(`/assistant/conversations/${id}/regenerate`, null, { timeout: ASK_TIMEOUT });
      await loadDetail(id, true);
      list.refresh();
    } catch (e) {
      notify(askError(e), true);
    } finally {
      setBusy(null);
    }
  };

  // ─── Actions sur une conversation ───
  const patch = async (id: Uuid, body: Record<string, unknown>, message?: string) => {
    try {
      const r = await api.patch<ConversationDetail>(`/assistant/conversations/${id}`, body);
      if (id === shown.current) {
        setDetail(r.data);
        setMsgs(r.data.messages);
      }
      list.refresh();
      if (message) notify(message);
      return r.data;
    } catch (e) {
      notify(errMsg(e), true);
      return null;
    }
  };

  const pin = (c: Pick<ConversationSummary, "id" | "pinned">) =>
    patch(c.id, { pinned: !c.pinned }, c.pinned ? "Conversation désépinglée" : "Conversation épinglée");
  const archive = (c: Pick<ConversationSummary, "id" | "archived">) =>
    patch(
      c.id,
      { archived: !c.archived },
      c.archived ? "Conversation désarchivée" : "Conversation archivée : retrouvez-la dans « Archivées »",
    );

  const copyContent = async (id: Uuid) => {
    try {
      const c = id === detail?.id ? detail : (await api.get<ConversationDetail>(`/assistant/conversations/${id}`)).data;
      notify(
        (await copyText(conversationText(c)))
          ? "Contenu copié dans le presse-papiers"
          : "Copie refusée par le navigateur",
        false,
      );
    } catch (e) {
      notify(errMsg(e), true);
    }
  };

  const link = (id: Uuid) => `${window.location.origin}/assistant?c=${id}`;
  const share = async () => {
    if (!detail) return;
    const updated = await patch(detail.id, { shared: !detail.shared });
    if (!updated) return;
    if (updated.shared) {
      const copied = await copyText(link(updated.id));
      notify(copied ? "Conversation partagée en lecture seule : lien copié" : "Conversation partagée en lecture seule");
    } else notify("Partage arrêté : la conversation est de nouveau privée");
  };

  const exportPdf = async () => {
    if (!detail) return;
    setExporting(true);
    try {
      await downloadBlob(`/assistant/conversations/${detail.id}/export`, `${detail.title.slice(0, 60)}.pdf`, {
        format: "pdf",
      });
    } catch (e) {
      notify(errMsg(e), true);
    } finally {
      setExporting(false);
    }
  };

  const remove = async (c: Target) => {
    try {
      await api.delete(`/assistant/conversations/${c.id}`);
      if (c.id === current) select(null);
      list.refresh();
      notify("Conversation supprimée (les documents originaux sont conservés)");
    } catch (e) {
      notify(errMsg(e), true);
    }
  };

  const attach = async (ids: string[]) => {
    if (detail) {
      const r = await api.post<ConversationDetail>(`/assistant/conversations/${detail.id}/documents`, {
        document_ids: ids,
      });
      setDetail(r.data);
    } else {
      // Pas encore de conversation : elle est créée avec ses documents, avant la première question
      const r = await api.post<ConversationDetail>("/assistant/conversations", { document_ids: ids });
      shown.current = r.data.id;
      setDetail(r.data);
      setMsgs([]);
      setParams({ c: r.data.id });
    }
    list.refresh();
    notify(`${ids.length} document(s) joint(s) : l'assistant les privilégiera`);
  };

  const detach = async (docId: string) => {
    if (!detail) return;
    try {
      const r = await api.delete<ConversationDetail>(`/assistant/conversations/${detail.id}/documents/${docId}`);
      setDetail(r.data);
      list.refresh();
    } catch (e) {
      notify(errMsg(e), true);
    }
  };

  const lastUser = [...msgs].reverse().find((m) => m.role === "user");
  const lastAiIndex = msgs.map((m) => m.role).lastIndexOf("ai");
  const docs = detail?.documents ?? [];

  return (
    <div className="flex h-[calc(100vh-7.5rem)] flex-col gap-4 lg:h-[calc(100vh-6rem)]">
      {/* ─── En-tête ─── */}
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="rounded-xl bg-blue-600 p-2.5 text-white shadow-sm">
            <MessagesSquare size={24} />
          </span>
          <div className="min-w-0">
            <h1 className="flex flex-wrap items-center gap-2 text-xl font-bold text-slate-900 sm:text-2xl">
              Gestion des conversations
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                {list.counts ? list.counts.toutes + list.counts.archivees : "…"} conversation(s)
              </span>
            </h1>
            <p className="text-sm text-slate-500">Retrouvez et gérez vos échanges avec l'assistant DocuMind AI.</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            className="btn-secondary !px-3 lg:hidden"
            onClick={() => setShowList(!showList)}
            aria-expanded={showList}
          >
            <History size={16} />
            Historique
          </button>
          <button
            type="button"
            className="btn-secondary !px-3 xl:hidden"
            onClick={() => setShowContext(!showContext)}
            aria-expanded={showContext}
          >
            <PanelRight size={16} />
            <span className="hidden sm:inline">Contexte</span>
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => {
              select(null);
              input.current?.focus();
            }}
          >
            <Plus size={16} />
            <span className="hidden sm:inline">Nouvelle conversation</span>
          </button>
        </div>
      </header>

      {/* ─── Trois zones : historique · discussion · contexte ─── */}
      <div className="relative grid min-h-0 flex-1 gap-4 lg:grid-cols-[19rem_minmax(0,1fr)] xl:grid-cols-[19rem_minmax(0,1fr)_18rem]">
        <div className={`min-h-0 ${showList ? "absolute inset-0 z-20 lg:static" : "hidden lg:block"}`}>
          <ConversationList
            filters={filters}
            onFilters={setFilters}
            items={list.items}
            total={list.total}
            counts={list.counts}
            loading={list.loading}
            error={list.error}
            hasMore={list.hasMore}
            onMore={list.more}
            current={current}
            onOpen={select}
            actions={{
              pin,
              rename: (c) => setRenaming(c),
              archive,
              copy: (c) => copyContent(c.id),
              remove: (c) => setDeleting(c),
            }}
          />
        </div>

        <section className="card flex min-h-0 min-w-0 flex-col overflow-hidden">
          {/* Barre de la conversation */}
          <div className="shrink-0 border-b border-slate-100 px-4 py-3">
            <div className="flex items-start gap-2">
              <div className="min-w-0 flex-1">
                <h2 className="flex items-center gap-1.5 truncate font-semibold text-slate-900">
                  {detail?.pinned && <Pin size={14} className="shrink-0 fill-blue-500 text-blue-500" />}
                  <span className="truncate">{detail?.title ?? "Nouvelle conversation"}</span>
                </h2>
                <p className="text-xs text-slate-500">
                  {detail
                    ? `Dernière activité ${activityLabel(detail.updated_at).toLowerCase()} · ${detail.messages.length} message(s)${detail.archived ? " · archivée" : ""}`
                    : "Posez une question pour démarrer : la conversation sera enregistrée automatiquement."}
                </p>
              </div>
              {detail?.owner && (
                <div className="flex shrink-0 items-center gap-0.5">
                  <button
                    type="button"
                    onClick={() => pin(detail)}
                    className={`rounded-md p-1.5 transition hover:bg-slate-100 ${detail.pinned ? "text-blue-600" : "text-slate-400 hover:text-slate-700"}`}
                    aria-label={detail.pinned ? "Désépingler" : "Épingler"}
                    title={detail.pinned ? "Désépingler" : "Épingler"}
                  >
                    {detail.pinned ? <PinOff size={16} /> : <Pin size={16} />}
                  </button>
                  <button
                    type="button"
                    onClick={share}
                    className={`rounded-md p-1.5 transition hover:bg-slate-100 ${detail.shared ? "text-emerald-600" : "text-slate-400 hover:text-slate-700"}`}
                    aria-label={detail.shared ? "Arrêter le partage" : "Partager avec mon équipe"}
                    title={
                      detail.shared
                        ? "Partagée en lecture seule · cliquer pour arrêter"
                        : "Partager avec mon équipe (lecture seule)"
                    }
                  >
                    <Share2 size={16} />
                  </button>
                  <ActionMenu
                    label="Autres actions"
                    actions={[
                      { label: "Renommer", icon: Pencil, onSelect: () => setRenaming(detail) },
                      {
                        label: detail.archived ? "Désarchiver" : "Archiver",
                        icon: detail.archived ? ArchiveRestore : Archive,
                        onSelect: () => archive(detail),
                      },
                      { label: "Copier le contenu", icon: Copy, onSelect: () => copyContent(detail.id) },
                      { label: "Exporter en PDF", icon: FileDown, onSelect: exportPdf },
                      { label: "Supprimer", icon: Trash2, onSelect: () => setDeleting(detail), danger: true },
                    ]}
                  />
                </div>
              )}
            </div>
            {docs.length > 0 && (
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                  Documents utilisés
                </span>
                {docs.slice(0, 3).map((d) => (
                  <Link
                    key={d.id}
                    to={`/documents/${d.id}`}
                    className="inline-flex max-w-[14rem] items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600 hover:bg-blue-50 hover:text-blue-700"
                  >
                    <FileText size={11} className="shrink-0" />
                    <span className="truncate">{d.filename}</span>
                  </Link>
                ))}
                {docs.length > 3 && (
                  <button
                    type="button"
                    onClick={() => setShowContext(true)}
                    className="text-[11px] font-medium text-blue-600 hover:underline xl:pointer-events-none xl:text-slate-400 xl:no-underline"
                  >
                    +{docs.length - 3}
                  </button>
                )}
              </div>
            )}
          </div>

          {readOnly && (
            <p className="flex shrink-0 items-center gap-2 border-b border-amber-100 bg-amber-50 px-4 py-2 text-xs text-amber-800">
              <Lock size={13} />
              Conversation partagée par un collègue : lecture seule.
            </p>
          )}

          {/* Messages */}
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
            {loadingConv && (
              <div className="space-y-3">
                <div className="shimmer ml-auto h-10 w-2/3 rounded-2xl" />
                <div className="shimmer h-24 w-5/6 rounded-2xl" />
              </div>
            )}

            {!loadingConv && msgs.length === 0 && !busy && (
              <div className="flex h-full flex-col items-center justify-center gap-4 text-center">
                <Sparkles className="animate-pop text-blue-500" size={34} />
                <div>
                  <p className="font-medium text-slate-700">Que voulez-vous savoir sur vos documents ?</p>
                  <p className="mt-1 text-sm text-slate-500">
                    Les totaux sont calculés par le code, pas par l'IA. Vous pourrez poser des questions de suivi (« et
                    ce trimestre ? »).
                  </p>
                </div>
                <div className="grid w-full max-w-2xl gap-2 text-left sm:grid-cols-2 lg:grid-cols-3">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s.question}
                      type="button"
                      className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-left transition hover:border-blue-300 hover:bg-blue-50/50 disabled:opacity-50"
                      onClick={() => ask(s.question)}
                      disabled={readOnly}
                    >
                      <span className="block text-[11px] font-semibold uppercase tracking-wide text-blue-700">
                        {s.category}
                      </span>
                      <span className="text-sm text-slate-800">{s.question}</span>
                    </button>
                  ))}
                </div>
                {caps.data && (
                  <p className="max-w-xl text-xs text-slate-600">
                    {caps.data.vector
                      ? "Recherche par mots-clés et par le sens activée : l'assistant choisit la méthode adaptée à chaque question."
                      : "Recherche par mots-clés active. La recherche par le sens n'est pas configurée : un administrateur peut l'activer dans Qualité & conformité › Recherche vectorielle."}
                  </p>
                )}
              </div>
            )}

            {!loadingConv &&
              msgs.map((m, i) =>
                m.role === "user" ? (
                  <div key={i} className="bubble-user" dir="auto">
                    <p className="whitespace-pre-wrap break-words">{m.text}</p>
                  </div>
                ) : (
                  <div key={i} className={`bubble-ai ${m.failed ? "!border-red-200 !bg-red-50" : ""}`} dir="auto">
                    {m.failed ? <p className="text-red-700">{m.text}</p> : <Markdown text={m.text} />}
                    {m.data?.blocks || m.data?.notices || m.data?.explain ? (
                      <AnswerBlocks data={m.data} />
                    ) : (
                      <>
                        {m.data?.facts && (
                          <div className="mt-2 flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-xs text-emerald-700">
                            <Calculator size={14} />
                            {m.data.facts.count} facture(s){m.data.facts.supplier ? ` · ${m.data.facts.supplier}` : ""}
                            {m.data.facts.period ? ` · ${m.data.facts.period}` : ""} — total TTC{" "}
                            <b className="tabular-nums">{fmtNum(m.data.facts.total_ttc)}</b>
                            <span className="text-emerald-600/70">(calculé exactement)</span>
                          </div>
                        )}
                        {!!m.data?.sources.length && (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {m.data.sources.map((s) => (
                              <Link
                                key={`${s.id}-${s.ref}`}
                                to={`/documents/${s.id}`}
                                className="inline-flex max-w-full items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600 transition hover:bg-blue-50 hover:text-blue-700"
                              >
                                <FileText size={12} className="shrink-0" />
                                <span className="truncate">
                                  #{s.ref} {typeLabel(s.doc_type)} · {s.filename}
                                </span>
                              </Link>
                            ))}
                          </div>
                        )}
                      </>
                    )}
                    <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1">
                      {m.data && <span className="text-[11px] text-slate-400">{answerOrigin(m.data)}</span>}
                      {m.created_at && (
                        <time className="text-[11px] text-slate-400" dateTime={m.created_at}>
                          · {fullDate(m.created_at)}
                        </time>
                      )}
                      {!m.failed && <CopyButton text={m.text} />}
                      {!m.failed && i === lastAiIndex && detail?.owner && (
                        <button
                          type="button"
                          onClick={regenerate}
                          disabled={!!busy}
                          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                        >
                          <RefreshCw size={12} className={busy === "regenerate" ? "animate-spin" : ""} />
                          Régénérer
                        </button>
                      )}
                      {m.failed && i === msgs.length - 1 && lastUser && (
                        <button
                          type="button"
                          onClick={() => ask(lastUser.text, true)}
                          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-medium text-red-700 hover:bg-red-100"
                        >
                          <RotateCcw size={12} />
                          Réessayer
                        </button>
                      )}
                    </div>
                  </div>
                ),
              )}

            {busy && (
              <div className="bubble-ai flex items-center gap-2 text-slate-500">
                <span className="flex gap-1">
                  <span className="dot" />
                  <span className="dot" />
                  <span className="dot" />
                </span>
                {busy === "regenerate" ? "Nouvelle réponse en cours…" : "L'assistant analyse vos documents…"}
              </div>
            )}
            <div ref={end} />
          </div>

          {/* Saisie */}
          {!readOnly && (
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault();
                ask(q);
              }}
              className="flex shrink-0 items-center gap-2 border-t border-slate-100 p-3"
            >
              <button
                type="button"
                onClick={() => setAttaching(true)}
                disabled={!!busy}
                className="rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 hover:text-blue-600 disabled:opacity-50"
                aria-label="Joindre un document"
                title="Joindre un document existant à la conversation"
              >
                <Paperclip size={18} />
              </button>
              <input
                ref={input}
                className="input"
                dir="auto"
                maxLength={500}
                placeholder="Posez votre question sur vos documents..."
                aria-label="Question"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                disabled={!!busy}
              />
              <button className="btn-primary" disabled={!!busy || q.trim().length < 3} aria-label="Envoyer">
                <Send size={16} />
                <span className="hidden sm:inline">Envoyer</span>
              </button>
            </form>
          )}
        </section>

        <div
          className={`min-h-0 ${showContext ? "absolute inset-y-0 right-0 z-20 w-full max-w-sm xl:static xl:max-w-none" : "hidden xl:block"}`}
        >
          <ContextPanel
            conv={detail}
            exporting={exporting}
            onAttach={() => setAttaching(true)}
            onDetach={detach}
            onExport={exportPdf}
            onShare={share}
            onCopyLink={async () =>
              notify((await copyText(link(detail!.id))) ? "Lien copié" : "Copie refusée par le navigateur")
            }
            onArchive={() => detail && archive(detail)}
            onDelete={() => detail && setDeleting(detail)}
            onClose={showContext ? () => setShowContext(false) : undefined}
          />
        </div>
      </div>

      {/* ─── Fenêtres ─── */}
      {renaming && (
        <RenameDialog
          initial={renaming.title}
          onClose={() => setRenaming(null)}
          onSave={async (title) => void (await patch(renaming.id, { title }, "Conversation renommée"))}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title="Supprimer la conversation ?"
          message={
            <>
              <p>
                « <b>{deleting.title}</b> » et tous ses messages seront supprimés définitivement.
              </p>
              <p className="mt-2 text-slate-500">
                Les documents associés ne sont pas supprimés : ils restent dans vos documents.
              </p>
            </>
          }
          confirmLabel="Supprimer définitivement"
          onConfirm={() => remove(deleting)}
          onClose={() => setDeleting(null)}
        />
      )}
      {attaching && (
        <AttachDialog already={docs.map((d) => d.id)} onAttach={attach} onClose={() => setAttaching(false)} />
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
