/// <reference lib="webworker" />
// Web Worker that hosts Pyodide and the repository's FastAPI app.
import dispatchSource from './sentinel_dispatch.py?raw';
import { BUNDLE_URL, PYODIDE_BASE, PYODIDE_VERSION } from './config.ts';
import { bootEngine, EngineBootError, type PyodideLike } from './engineBoot.ts';
import type { EngineStage, FromWorker, ToWorker } from './protocol.ts';

declare const self: DedicatedWorkerGlobalScope;

const TAG = '[sentinel-demo]';
let handle: ((requestJson: string) => Promise<string>) | null = null;
let booting: Promise<void> | null = null;

function post(message: FromWorker) {
  self.postMessage(message);
}

function status(stage: EngineStage, message: string) {
  console.info(`${TAG} ${stage}: ${message}`);
  post({ type: 'status', stage, message });
}

function fail(stage: EngineStage, message: string, detail: string, hint?: string) {
  console.error(`${TAG} FAILED at stage "${stage}": ${message}\n${detail}${hint ? `\nHint: ${hint}` : ''}`);
  post({ type: 'error', stage, message, detail: hint ? `${detail}\n\nHint: ${hint}` : detail });
}

async function fetchBytes(url: string, label: string): Promise<Uint8Array> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${label}: GET ${url} returned ${response.status} ${response.statusText}`);
  return new Uint8Array(await response.arrayBuffer());
}

async function boot() {
  let stage: EngineStage = 'runtime';
  try {
    status('runtime', `Downloading the Python runtime (Pyodide ${PYODIDE_VERSION})`);
    const moduleUrl = `${PYODIDE_BASE}pyodide.mjs`;
    let loadPyodide: (options: { indexURL: string }) => Promise<PyodideLike>;
    try {
      ({ loadPyodide } = await import(/* @vite-ignore */ moduleUrl));
    } catch (error) {
      throw new EngineBootError(
        'runtime',
        `Could not load ${moduleUrl}`,
        String(error instanceof Error ? error.stack || error.message : error),
      );
    }
    const pyodide = await loadPyodide({ indexURL: PYODIDE_BASE });
    console.info(`${TAG} Pyodide ${pyodide.version} loaded from ${PYODIDE_BASE}`);

    stage = 'download';
    status('download', 'Downloading the engine and AEP data');
    let bundle: Uint8Array;
    try {
      bundle = await fetchBytes(BUNDLE_URL, 'python bundle');
    } catch (error) {
      throw new EngineBootError(
        'download',
        'Could not download python-bundle.zip',
        String(error instanceof Error ? error.message : error),
      );
    }
    console.info(`${TAG} python-bundle.zip: ${bundle.byteLength} bytes`);

    const result = await bootEngine({
      pyodide,
      bundle,
      dispatchSource,
      onStatus: status,
    });
    handle = result.handle;
    if (result.report.version_warning) {
      console.warn(`${TAG} version drift from the pinned set: ${String(result.report.version_warning)}`);
    }
    console.info(`${TAG} engine ready ${JSON.stringify(result.report)}`);
    post({ type: 'ready', report: result.report });
  } catch (error) {
    if (error instanceof EngineBootError) {
      const hint = error.stage === 'engine'
        ? 'The Python traceback above names the failing import. A pydantic or fastapi ImportError usually means the pinned Pyodide and package versions drifted apart (see docs/pages-demo.md).'
        : error.stage === 'download'
          ? 'python-bundle.zip is produced by scripts/build_pages_bundle.py at build time. If it is missing from the deployed site, the Pages workflow skipped that step.'
          : error.stage === 'packages'
          ? `A Python package failed to load. Check that ${PYODIDE_BASE} is reachable and that PYODIDE_VERSION in web/src/demo/config.ts matches a published Pyodide release.`
          : undefined;
      fail(error.stage, error.message, error.detail, hint);
    } else {
      fail(stage, 'Unexpected error while starting the engine', String(error instanceof Error ? error.stack || error.message : error));
    }
  }
}

self.addEventListener('message', async (event: MessageEvent<ToWorker>) => {
  const message = event.data;
  if (message.type === 'init') {
    booting ??= boot();
    return;
  }
  if (message.type === 'request') {
    if (!handle) {
      post({ type: 'request-error', id: message.id, message: 'The Python engine is not ready yet' });
      return;
    }
    try {
      const raw = await handle(JSON.stringify(message.request));
      post({ type: 'response', id: message.id, response: JSON.parse(raw) });
    } catch (error) {
      const text = String(error instanceof Error ? error.stack || error.message : error);
      console.error(`${TAG} dispatch crashed for ${message.request.method} ${message.request.path}\n${text}`);
      post({ type: 'request-error', id: message.id, message: text });
    }
  }
});
