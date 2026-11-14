/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL de l'API (défaut : « /api », même origine) */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
