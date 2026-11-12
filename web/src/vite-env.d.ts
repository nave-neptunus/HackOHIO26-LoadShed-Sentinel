/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "1" in the GitHub Pages build: run the Python engine in the browser. */
  readonly VITE_STATIC_DEMO?: string;
  /** Optional self-hosted Pyodide distribution URL (offline verification). */
  readonly VITE_PYODIDE_BASE?: string;
}
