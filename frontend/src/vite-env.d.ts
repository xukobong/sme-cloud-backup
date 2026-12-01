/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** 'true' only in the GitHub Pages demonstration build (npm run build:demo). */
  readonly VITE_DEMO?: string;
}
