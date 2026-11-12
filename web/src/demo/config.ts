// Pinned runtime for the static demo. See docs/pages-demo.md for why these exact
// versions. fastapi, starlette, pydantic and anyio are Pyodide's own builds, so
// pydantic_core (a compiled wasm module) always matches pydantic.
export const PYODIDE_VERSION = '0.29.5';

const DEFAULT_PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

// Read through a guard so this module also loads outside Vite (Node harness).
const env: Record<string, string | undefined> =
  (import.meta as unknown as { env?: Record<string, string | undefined> }).env ?? {};

function withSlash(value: string): string {
  return value.endsWith('/') ? value : `${value}/`;
}

// VITE_PYODIDE_BASE lets a build point at a self-hosted copy of the Pyodide
// distribution (used for offline browser verification). Default is jsDelivr.
export const PYODIDE_BASE = withSlash(
  env.VITE_PYODIDE_BASE || DEFAULT_PYODIDE_BASE,
);

// Loaded by name from the Pyodide package index (no PyPI or micropip at runtime).
// Pyodide resolves fastapi's dependencies (starlette, pydantic, pydantic_core,
// anyio, typing-extensions, typing-inspection, annotated-types, sniffio).
export const PYODIDE_PACKAGES = ['fastapi', 'pydantic'];

export const EXPECTED_VERSIONS: Record<string, string> = {
  fastapi: '0.116.1',
  starlette: '0.47.2',
  pydantic: '2.12.5',
};

export const APP_DIR = '/home/pyodide/app';
export const GLUE_DIR = '/home/pyodide/glue';

// Vite sets BASE_URL to the configured base ('/' locally, the repo path on Pages).
export const BASE_URL: string = env.BASE_URL || '/';
export const BUNDLE_URL = `${BASE_URL}python-bundle.zip`;
