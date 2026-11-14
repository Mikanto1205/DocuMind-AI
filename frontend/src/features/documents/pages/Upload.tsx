import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CloudUpload, FileText, FolderOpen, Mail, Plug, ScanLine, X } from "lucide-react";
import ProgressBar from "@/shared/components/ProgressBar";
import RecentDocuments from "@/features/documents/components/RecentDocuments";
import StatusBadge from "@/shared/components/StatusBadge";
import { useFetch } from "@/shared/hooks/useFetch";
import { api, errMsg } from "@/shared/api/client";
import type { DocumentItem } from "@/features/documents/types";
import { fmtSize } from "@/shared/utils";

interface Ingestion {
  folder: { enabled: boolean; path: string };
  email: { enabled: boolean; host: string | null };
}

type Phase = "idle" | "upload" | "process" | "done" | "error";

const EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"];
const MAX_MB = 10;
const PENDING = ["uploaded", "processing"];
const STAGES: Record<string, string> = { ocr: "Lecture OCR", ia: "Extraction IA", regles: "Contrôles et anomalies" };

/** Motif de refus avant l'envoi (mêmes contrôles que le serveur : ingest_service.validate). */
function rejectReason(f: File): string | null {
  const ext = f.name.includes(".") ? f.name.slice(f.name.lastIndexOf(".")).toLowerCase() : "";
  if (!EXTENSIONS.includes(ext))
    return `format non pris en charge${ext ? ` (${ext})` : ""} : PDF, JPG, PNG, TIFF ou WEBP uniquement`;
  if (f.size === 0) return "fichier vide";
  if (f.size > MAX_MB * 1024 * 1024) return `trop volumineux (${fmtSize(f.size)}, maximum ${MAX_MB} Mo)`;
  return null;
}

export default function Upload() {
  const [files, setFiles] = useState<File[]>([]);
  const [rejected, setRejected] = useState<string[]>([]);
  const [sent, setSent] = useState<DocumentItem[]>([]);
  const [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState(0); // 0-100 : octets envoyés
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const nav = useNavigate();
  const { data: ing } = useFetch<Ingestion>("/system/ingestion");

  // Pendant le traitement OCR/IA, la barre progresse par paliers (estimation)
  useEffect(() => {
    if (phase !== "process") return;
    const t = setInterval(() => setProgress((p) => (p >= 95 ? 95 : p + 1)), 900);
    return () => clearInterval(t);
  }, [phase]);

  // Suivi des documents envoyés : l'OCR/IA tourne en arrière-plan, on interroge jusqu'au résultat
  useEffect(() => {
    if (!sent.some((d) => PENDING.includes(d.status))) return;
    const t = setInterval(async () => {
      const next = await Promise.all(
        sent.map((d) =>
          PENDING.includes(d.status)
            ? api
                .get<DocumentItem>(`/documents/${d.id}`)
                .then((r) => r.data)
                .catch(() => d)
            : d,
        ),
      );
      setSent(next);
    }, 2000);
    return () => clearInterval(t);
  }, [sent]);

  // Lot analysé sans échec : on présente la liste des documents comme avant.
  // En cas d'échec, on reste ici pour que le message reste visible.
  useEffect(() => {
    if (!sent.length || sent.some((d) => PENDING.includes(d.status) || d.status === "erreur")) return;
    const t = setTimeout(() => nav("/documents"), 1200);
    return () => clearTimeout(t);
  }, [sent, nav]);

  const add = (list: FileList | null) => {
    if (!list) return;
    const ok: File[] = [];
    const ko: string[] = [];
    for (const f of Array.from(list)) {
      const reason = rejectReason(f);
      if (reason) ko.push(`${f.name} : ${reason}`);
      else ok.push(f);
    }
    setRejected(ko);
    setFiles((prev) => [...prev, ...ok]);
    if (ok.length && phase === "done") setPhase("idle"); // nouveau lot après un envoi
  };

  const send = async () => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    setPhase("upload");
    setProgress(0);
    setError("");
    setRejected([]);
    try {
      const r = await api.post<DocumentItem[]>("/documents/upload", fd, {
        onUploadProgress: (e) => {
          const pct = Math.round((e.loaded * 100) / (e.total || 1));
          setProgress(pct);
          if (pct >= 100) setPhase("process"); // bascule : envoi terminé, traitement en cours
        },
      });
      setPhase("done");
      setProgress(100);
      // Un seul fichier : on ouvre tout de suite sa fiche (scan visuel du document, étapes OCR → IA → règles,
      // résultats, et message d'erreur s'il échoue). Un lot : suivi de chaque fichier ici.
      if (r.data.length === 1) {
        setTimeout(() => nav(`/documents/${r.data[0].id}`), 400);
        return;
      }
      setSent(r.data);
      setFiles([]);
    } catch (e) {
      setError(errMsg(e));
      setPhase("error");
    }
  };

  const reset = () => {
    setFiles([]);
    setSent([]);
    setRejected([]);
    setProgress(0);
    setPhase("idle");
    setError("");
  };

  const failed = sent.filter((d) => d.status === "erreur").length;
  const running = sent.filter((d) => PENDING.includes(d.status)).length;

  const sources = [
    { label: "Dépôt web", icon: CloudUpload, ready: true, hint: "Cette page" },
    { label: "API", icon: Plug, ready: true, hint: "POST /api/documents/upload" },
    {
      label: "Dossier surveillé / scanner réseau",
      icon: FolderOpen,
      ready: !!ing?.folder.enabled,
      hint: ing?.folder.path ?? "…",
    },
    {
      label: "E-mail entrant",
      icon: Mail,
      ready: !!ing?.email.enabled,
      hint: ing?.email.host ?? "IMAP_HOST à renseigner dans .env",
    },
  ];

  const busy = phase === "upload" || phase === "process";
  const tone = phase === "error" ? "red" : phase === "done" ? "emerald" : "blue";
  const label =
    phase === "upload"
      ? `Envoi des fichiers… ${progress}%`
      : phase === "process"
        ? "Analyse OCR + IA en cours…"
        : phase === "done"
          ? "Envoyé, ouverture…"
          : phase === "error"
            ? "Échec de l'envoi"
            : "";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Nouveau traitement</h1>
        <p className="text-sm text-slate-500">
          Importez vos documents : l'OCR et l'IA démarrent automatiquement. Les fichiers sont chiffrés au repos.
        </p>
      </div>

      <div
        role="button"
        tabIndex={0}
        aria-label="Déposer des fichiers"
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          add(e.dataTransfer.files);
        }}
        onClick={() => !busy && input.current?.click()}
        className={`rounded-xl border-2 border-dashed p-8 text-center transition-all duration-300 sm:p-12 ${
          busy
            ? "cursor-not-allowed opacity-60 border-slate-300 bg-slate-50"
            : drag
              ? "scale-[1.015] cursor-pointer border-blue-500 bg-blue-50 shadow-lg shadow-blue-100"
              : "cursor-pointer border-blue-300 bg-white hover:bg-blue-50/50"
        }`}
      >
        <CloudUpload
          className={`mx-auto text-blue-600 transition-transform duration-300 ${drag ? "-translate-y-2 scale-110" : ""}`}
          size={44}
        />
        <p className="mt-3 font-medium text-slate-800">Glissez vos fichiers ici ou cliquez pour parcourir</p>
        <p className="mt-1 text-xs text-slate-500">Formats acceptés : PDF, JPG, PNG, TIFF, WEBP (max 10 Mo)</p>
        <input
          ref={input}
          type="file"
          multiple
          hidden
          accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.webp"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      {rejected.length > 0 && (
        <div
          role="alert"
          className="animate-fade rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          <p className="font-medium">{rejected.length} fichier(s) refusé(s), non ajouté(s) à l'envoi :</p>
          <ul className="mt-1 list-disc pl-5">
            {rejected.map((r) => (
              <li key={r} className="break-all">
                {r}
              </li>
            ))}
          </ul>
        </div>
      )}

      {sent.length > 0 && (
        <div className="card p-4" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-medium text-slate-900">Résultat de l'import</p>
            <p className="text-sm text-slate-500">
              {running > 0 ? `${running} en cours d'analyse · ` : ""}
              {sent.length - running - failed} prêt(s)
              {failed > 0 && <span className="font-medium text-red-600"> · {failed} en échec</span>}
            </p>
          </div>
          <ul className="mt-2 divide-y divide-slate-100">
            {sent.map((d) => (
              <li key={d.id} className="py-2">
                <div className="flex items-center gap-3">
                  <FileText
                    size={18}
                    className={`shrink-0 ${d.status === "erreur" ? "text-red-500" : "text-slate-400"}`}
                  />
                  <span className="min-w-0 flex-1 truncate text-sm" dir="auto">
                    {d.filename}
                  </span>
                  {d.status === "processing" && d.stage && STAGES[d.stage] && (
                    <span className="animate-pulse text-xs text-blue-600">{STAGES[d.stage]}…</span>
                  )}
                  <StatusBadge status={d.status} />
                  <Link to={`/documents/${d.id}`} className="text-sm text-blue-600 hover:underline">
                    {PENDING.includes(d.status) ? "Voir l'analyse" : "Ouvrir"}
                  </Link>
                </div>
                {d.status === "erreur" && (
                  <p role="alert" className="animate-fade mt-1 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
                    {d.error_message || "Échec du traitement"}
                  </p>
                )}
              </li>
            ))}
          </ul>
          {running === 0 && failed === 0 && (
            <p className="animate-fade mt-3 text-sm text-emerald-700">
              Analyse terminée : ouverture de la liste des documents…
            </p>
          )}
          {running === 0 && failed > 0 && (
            <button className="btn-secondary mt-3" onClick={reset}>
              Nouveau lot
            </button>
          )}
        </div>
      )}

      {files.length > 0 && (
        <div className="card p-4">
          <ul className="divide-y divide-slate-100">
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center gap-3 py-2">
                <FileText size={18} className="shrink-0 text-slate-400" />
                <span className="min-w-0 flex-1 truncate text-sm">{f.name}</span>
                <span className="text-xs text-slate-500">{fmtSize(f.size)}</span>
                <button
                  disabled={busy}
                  className="rounded p-1 transition hover:bg-slate-100 disabled:opacity-40"
                  onClick={() => setFiles(files.filter((_, j) => j !== i))}
                  aria-label="Retirer"
                >
                  <X size={16} />
                </button>
              </li>
            ))}
          </ul>

          {phase !== "idle" && (
            <div className="mt-4 space-y-2">
              <ProgressBar
                value={progress}
                label={label}
                tone={tone}
                animated={phase === "upload" || phase === "process"}
                showValue={phase !== "process"}
              />
              {phase === "process" && (
                <p className="text-xs text-slate-500">
                  Le texte du document est analysé par Groq : comptez de quelques secondes à une minute. Vous pouvez
                  quitter cette page, le traitement continue en arrière-plan.
                </p>
              )}
            </div>
          )}

          {error && <p className="animate-fade mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}

          <div className="mt-4 flex flex-wrap gap-2">
            {phase === "idle" || phase === "error" ? (
              <button className="btn-primary" onClick={send}>
                Lancer le traitement ({files.length})
              </button>
            ) : phase === "done" ? (
              <button className="btn-secondary" onClick={reset}>
                Nouveau lot
              </button>
            ) : (
              <button className="btn-secondary" disabled>
                En cours…
              </button>
            )}
            {phase === "error" && (
              <button className="btn-secondary" onClick={reset}>
                Réinitialiser
              </button>
            )}
          </div>
        </div>
      )}

      <div>
        <p className="mb-2 flex items-center gap-2 text-sm font-medium text-slate-700">
          <ScanLine size={16} />
          Canaux d'ingestion
        </p>
        <div className="stagger grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {sources.map(({ label, icon: Icon, ready, hint }) => (
            <div key={label} className="card p-4 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 font-medium text-slate-800">
                  <Icon size={16} className="text-blue-600" />
                  {label}
                </span>
                <span
                  className={`rounded-full px-2 py-0.5 text-xs ${ready ? "bg-emerald-100 text-emerald-700" : "bg-slate-100 text-slate-500"}`}
                >
                  {ready ? "Actif" : "Inactif"}
                </span>
              </div>
              <p className="mt-2 break-all text-xs text-slate-400">{hint}</p>
            </div>
          ))}
        </div>
      </div>

      <RecentDocuments />
    </div>
  );
}
