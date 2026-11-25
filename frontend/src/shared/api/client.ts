import axios from "axios";

// Par défaut « /api » : même origine (proxy Vite en développement, reverse proxy Caddy en production)
export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || "/api" });

api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem("token");
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401 && !window.location.pathname.startsWith("/login")) {
      localStorage.removeItem("token");
      window.location.href = "/login";
    }
    return Promise.reject(err);
  },
);

export function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0]?.msg) return d[0].msg;
    if (d && typeof d === "object" && typeof d.message === "string") return d.message;
    return e.message;
  }
  return "Erreur inattendue";
}

/** Détail structuré renvoyé par le serveur : message et liste d'erreurs (ex. correspondances invalides). */
export function errDetail(e: unknown): { message: string; errors: string[] } {
  const d = axios.isAxiosError(e) ? e.response?.data?.detail : null;
  const raw = d && typeof d === "object" && !Array.isArray(d) && Array.isArray(d.errors) ? d.errors : [];
  const errors = raw.map((x: unknown) =>
    typeof x === "string"
      ? x
      : `${(x as { target?: string }).target ?? ""} : ${(x as { message?: string }).message ?? ""}`,
  );
  return { message: errMsg(e), errors };
}

export async function downloadBlob(url: string, filename: string, params?: object) {
  const r = await api.get(url, { params, responseType: "blob" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
