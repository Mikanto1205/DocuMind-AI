import { useEffect, useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail, ScanText } from "lucide-react";
import { DocumentScanArt } from "@/features/auth/components/DocumentScanArt";
import { useAuth } from "@/features/auth/useAuth";
import { errMsg } from "@/shared/api/client";
import { useToast } from "@/shared/components/toast/useToast";

const DEMO = import.meta.env.DEV
  ? [
      ["Administrateur", "admin@documind.mg", "Admin123!"],
      ["Superviseur", "superviseur@documind.mg", "randriatiana123!"],
      ["Opérateur", "operateur@documind.mg", "Oper123!"],
      ["Auditeur", "auditeur@documind.mg", "Audit123!"],
    ]
  : [];

export default function Login() {
  useEffect(() => {
    document.title = "Connexion · DocuMind AI";
  }, []);
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const toast = useToast();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      nav("/");
    } catch (err) {
      setError(errMsg(err));
      toast.error("Échec de connexion. Vérifiez vos informations.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-hero flex min-h-screen items-center justify-center p-4 sm:p-8">
      <div className="dm-enter grid w-full max-w-5xl grid-cols-1 overflow-hidden rounded-2xl bg-white shadow-2xl lg:grid-cols-[1.15fr_1fr]">
        <div className="relative hidden min-h-[36rem] flex-col justify-between overflow-hidden bg-gradient-to-br from-blue-700 via-navy-700 to-navy-900 py-10 pl-10 pr-28 text-white lg:flex">
          <div className="flex items-center gap-3">
            <ScanText size={30} className="text-blue-300" />
            <span className="text-xl font-bold">DocuMind AI</span>
          </div>
          <DocumentScanArt />
          <div>
            <h1 className="text-2xl font-bold leading-tight">Vos documents, notre intelligence.</h1>
            <p className="mt-2 text-sm text-blue-100">Lecture, extraction et contrôle automatiques de vos documents.</p>
          </div>
          {/* Courbe de séparation avec le formulaire */}
          <svg
            className="absolute inset-y-0 -right-px h-full w-28 drop-shadow-[-10px_0_14px_rgba(10,22,51,0.3)]"
            viewBox="0 0 100 600"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path d="M58 0C8 130 8 220 52 310C92 392 92 500 42 600H100V0Z" fill="#fff" />
          </svg>
        </div>

        <form onSubmit={submit} className="flex flex-col justify-center px-6 py-10 sm:px-12">
          <div className="mb-6 flex items-center justify-center gap-2 lg:hidden">
            <ScanText className="text-blue-600" size={28} />
            <span className="text-xl font-bold text-slate-900">DocuMind AI</span>
          </div>
          <div className="text-center">
            <h2 className="text-3xl font-semibold text-slate-800">Bienvenue</h2>
            <p className="mt-2 text-sm text-slate-500">Connectez-vous à votre espace documentaire</p>
          </div>

          <label htmlFor="login-email" className="sr-only">
            E-mail
          </label>
          <div className="relative mt-8">
            <Mail size={17} className="pointer-events-none absolute left-4 top-3 text-slate-400" />
            <input
              id="login-email"
              className="input !rounded-full !py-2.5 pl-11 pr-4"
              type="email"
              required
              autoComplete="username"
              placeholder="exemple@entreprise.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <label htmlFor="login-password" className="sr-only">
            Mot de passe
          </label>
          <div className="relative mt-4">
            <Lock size={17} className="pointer-events-none absolute left-4 top-3 text-slate-400" />
            <input
              id="login-password"
              className="input !rounded-full !py-2.5 pl-11 pr-11"
              type={show ? "text" : "password"}
              required
              autoComplete="current-password"
              placeholder="Mot de passe"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <button
              type="button"
              onClick={() => setShow(!show)}
              className="absolute right-4 top-2.5 text-slate-400 hover:text-slate-600"
              aria-label={show ? "Masquer le mot de passe" : "Afficher le mot de passe"}
            >
              {show ? <EyeOff size={18} /> : <Eye size={18} />}
            </button>
          </div>
          <p className="mt-2 text-center text-xs text-slate-500">
            Mot de passe oublié ? Contactez votre administrateur.
          </p>

          {error && <p className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">{error}</p>}
          <button className="btn-primary mx-auto mt-6 !rounded-full !px-12 !py-2.5" disabled={busy}>
            {busy ? "Connexion…" : "Se connecter"}
          </button>

          {DEMO.length > 0 && (
            <div className="mt-8 border-t border-slate-100 pt-4 text-center">
              <p className="mb-2 text-xs text-slate-400">Comptes de démonstration</p>
              <div className="flex flex-wrap justify-center gap-2">
                {DEMO.map(([label, mail, pwd]) => (
                  <button
                    type="button"
                    key={mail}
                    onClick={() => {
                      setEmail(mail);
                      setPassword(pwd);
                    }}
                    className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-600 hover:bg-blue-50"
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
