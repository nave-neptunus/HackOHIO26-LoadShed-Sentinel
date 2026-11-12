// Boot sequence for the Python engine. Pure TypeScript with no Vite-only
// imports, so the same code runs in the browser Web Worker and in the Node
// verification harness (web/scripts/verify-pyodide-node.mjs).
import { APP_DIR, EXPECTED_VERSIONS, GLUE_DIR, PYODIDE_PACKAGES } from './config.ts';
import type { EngineStage } from './protocol.ts';

export interface PyodideLike {
  version: string;
  loadPackage(names: string | string[], options?: Record<string, unknown>): Promise<unknown>;
  unpackArchive(data: ArrayBuffer | Uint8Array, format: string, options?: { extractDir?: string }): void;
  runPythonAsync(code: string): Promise<unknown>;
  pyimport(name: string): { handle: (requestJson: string) => Promise<string> };
  FS: {
    mkdirTree(path: string): void;
    writeFile(path: string, data: string | Uint8Array): void;
  };
}

export interface BootInputs {
  pyodide: PyodideLike;
  bundle: Uint8Array;
  dispatchSource: string;
  onStatus?: (stage: EngineStage, message: string) => void;
}

export interface BootResult {
  handle: (requestJson: string) => Promise<string>;
  report: Record<string, unknown>;
}

export class EngineBootError extends Error {
  stage: EngineStage;
  detail: string;
  constructor(stage: EngineStage, message: string, detail: string) {
    super(message);
    this.name = 'EngineBootError';
    this.stage = stage;
    this.detail = detail;
  }
}

function describe(error: unknown): string {
  if (error instanceof Error) return error.stack ? `${error.message}\n${error.stack}` : error.message;
  return String(error);
}

async function step<T>(stage: EngineStage, message: string, run: () => Promise<T>, onStatus?: BootInputs['onStatus']): Promise<T> {
  onStatus?.(stage, message);
  try {
    return await run();
  } catch (error) {
    if (error instanceof EngineBootError) throw error;
    throw new EngineBootError(stage, `${message} failed`, describe(error));
  }
}

export async function bootEngine(inputs: BootInputs): Promise<BootResult> {
  const { pyodide, bundle, dispatchSource, onStatus } = inputs;

  await step('packages', 'Loading FastAPI, Starlette and Pydantic', async () => {
    await pyodide.loadPackage(PYODIDE_PACKAGES);
    // loadPackage can resolve without throwing when a wheel failed to fetch, so
    // prove each import here and name the one that is missing.
    await pyodide.runPythonAsync(
      [
        'import importlib',
        'for name in ("pydantic_core", "pydantic", "anyio", "starlette", "fastapi"):',
        '    try:',
        '        importlib.import_module(name)',
        '    except Exception as exc:',
        '        raise RuntimeError(f"cannot import {name}: {type(exc).__name__}: {exc}") from exc',
      ].join('\n'),
    );
  }, onStatus);

  await step('unpack', 'Unpacking the engine and AEP data', async () => {
    pyodide.FS.mkdirTree(APP_DIR);
    pyodide.FS.mkdirTree(GLUE_DIR);
    pyodide.unpackArchive(bundle, 'zip', { extractDir: APP_DIR });
    pyodide.FS.writeFile(`${GLUE_DIR}/sentinel_dispatch.py`, dispatchSource);
  }, onStatus);

  const report = await step('engine', 'Starting the API', async () => {
    const out = await pyodide.runPythonAsync(
      [
        'import sys',
        `for p in ("${GLUE_DIR}", "${APP_DIR}"):`,
        '    if p not in sys.path: sys.path.insert(0, p)',
        'import sentinel_dispatch',
        'await sentinel_dispatch.boot()',
      ].join('\n'),
    );
    return JSON.parse(String(out)) as Record<string, unknown>;
  }, onStatus);

  const versions = (report.versions ?? {}) as Record<string, string>;
  const mismatches = Object.entries(EXPECTED_VERSIONS).filter(([name, want]) => versions[name] !== want);
  if (mismatches.length) {
    report.version_warning = mismatches.map(([name, want]) => `${name}: expected ${want}, got ${versions[name]}`).join('; ');
  }

  const module = pyodide.pyimport('sentinel_dispatch');
  return { handle: (requestJson: string) => module.handle(requestJson), report };
}
