// Main-thread side of the engine: owns the worker, tracks boot status, and
// turns fetch-style requests into worker messages.
import type { EngineStage, FromWorker, ToWorker, WorkerRequest, WorkerResponse } from './protocol.ts';

export type EngineState =
  | { phase: 'booting'; stage: EngineStage; message: string }
  | { phase: 'ready'; report: unknown }
  | { phase: 'failed'; stage: EngineStage; message: string; detail: string };

type Listener = (state: EngineState) => void;

let worker: Worker | null = null;
let state: EngineState = { phase: 'booting', stage: 'runtime', message: 'Starting the Python engine' };
const listeners = new Set<Listener>();
const pending = new Map<number, { resolve: (r: WorkerResponse) => void; reject: (e: Error) => void }>();
let nextId = 1;
let readyPromise: Promise<void> | null = null;
let resolveReady: (() => void) | null = null;
let rejectReady: ((e: Error) => void) | null = null;

function setState(next: EngineState) {
  state = next;
  listeners.forEach(listener => listener(state));
}

export function getEngineState(): EngineState {
  return state;
}

export function subscribeEngine(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function startEngine(): Promise<void> {
  if (readyPromise) return readyPromise;
  readyPromise = new Promise<void>((resolve, reject) => {
    resolveReady = resolve;
    rejectReady = reject;
  });
  // A rejected readiness promise with no waiter must not log an unhandled rejection.
  readyPromise.catch(() => undefined);

  try {
    worker = new Worker(new URL('./pyodideWorker.ts', import.meta.url), { type: 'module', name: 'sentinel-python-engine' });
  } catch (error) {
    const detail = String(error instanceof Error ? error.stack || error.message : error);
    console.error('[sentinel-demo] could not create the engine worker\n' + detail);
    setState({ phase: 'failed', stage: 'runtime', message: 'This browser could not start a Web Worker', detail });
    rejectReady?.(new Error('worker unavailable'));
    return readyPromise;
  }

  worker.addEventListener('message', (event: MessageEvent<FromWorker>) => {
    const message = event.data;
    switch (message.type) {
      case 'status':
        setState({ phase: 'booting', stage: message.stage, message: message.message });
        break;
      case 'ready':
        setState({ phase: 'ready', report: message.report });
        resolveReady?.();
        break;
      case 'error':
        setState({ phase: 'failed', stage: message.stage, message: message.message, detail: message.detail });
        rejectReady?.(new Error(message.message));
        break;
      case 'response': {
        const entry = pending.get(message.id);
        pending.delete(message.id);
        entry?.resolve(message.response);
        break;
      }
      case 'request-error': {
        const entry = pending.get(message.id);
        pending.delete(message.id);
        entry?.reject(new Error(message.message));
        break;
      }
    }
  });
  worker.addEventListener('error', event => {
    const detail = `${event.message || 'worker error'} (${event.filename}:${event.lineno}:${event.colno})`;
    console.error('[sentinel-demo] engine worker crashed\n' + detail);
    setState({ phase: 'failed', stage: state.phase === 'booting' ? state.stage : 'engine', message: 'The engine worker crashed', detail });
    rejectReady?.(new Error('engine worker crashed'));
    pending.forEach(entry => entry.reject(new Error('engine worker crashed')));
    pending.clear();
  });

  const init: ToWorker = { type: 'init' };
  worker.postMessage(init);
  return readyPromise;
}

export async function engineRequest(request: WorkerRequest): Promise<WorkerResponse> {
  await startEngine();
  const current = worker;
  if (!current) throw new Error('engine worker is not running');
  return new Promise<WorkerResponse>((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    const message: ToWorker = { type: 'request', id, request };
    current.postMessage(message);
  });
}
