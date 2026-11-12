export type EngineStage = 'runtime' | 'download' | 'packages' | 'unpack' | 'engine' | 'ready';

export interface WorkerRequest {
  method: string;
  path: string;
  query: string;
  headers: [string, string][];
  body: string | null;
}

export interface WorkerResponse {
  status: number;
  headers: [string, string][];
  body: string;
  body_base64: boolean;
}

export type ToWorker =
  | { type: 'init' }
  | { type: 'request'; id: number; request: WorkerRequest };

export type FromWorker =
  | { type: 'status'; stage: EngineStage; message: string }
  | { type: 'ready'; report: unknown }
  | { type: 'error'; stage: EngineStage; message: string; detail: string }
  | { type: 'response'; id: number; response: WorkerResponse }
  | { type: 'request-error'; id: number; message: string };
