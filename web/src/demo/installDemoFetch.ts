// Routes the app's relative /api/* calls to the in-browser Python engine.
// Installed only when VITE_STATIC_DEMO=1. Everything else passes through.
import { BASE_URL } from './config.ts';
import { engineRequest } from './engineClient.ts';
import type { WorkerRequest } from './protocol.ts';

function apiPath(url: URL): string | null {
  if (url.origin !== window.location.origin) return null;
  const base = BASE_URL.replace(/\/$/, '');
  let path = url.pathname;
  if (base && path.startsWith(`${base}/`)) path = path.slice(base.length);
  return path.startsWith('/api/') ? path : null;
}

async function toWorkerRequest(input: RequestInfo | URL, init: RequestInit | undefined, path: string, url: URL): Promise<WorkerRequest> {
  const source = input instanceof Request ? input : null;
  const method = (init?.method ?? source?.method ?? 'GET').toUpperCase();
  const headers = new Headers(source?.headers);
  new Headers(init?.headers).forEach((value, key) => headers.set(key, value));
  let body: string | null = null;
  if (init?.body != null) {
    if (typeof init.body !== 'string') throw new TypeError('The static demo only supports string request bodies');
    body = init.body;
  } else if (source && method !== 'GET' && method !== 'HEAD') {
    body = await source.clone().text();
  }
  return {
    method,
    path,
    query: url.search.replace(/^\?/, ''),
    headers: [...headers.entries()],
    body: body === '' ? null : body,
  };
}

export function installDemoFetch(): void {
  const realFetch = window.fetch.bind(window);

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = input instanceof Request ? input.url : String(input);
    let url: URL;
    try {
      url = new URL(raw, window.location.href);
    } catch {
      return realFetch(input, init);
    }
    const path = apiPath(url);
    if (path === null) return realFetch(input, init);

    const signal = init?.signal ?? (input instanceof Request ? input.signal : null);
    if (signal?.aborted) throw new DOMException('The operation was aborted.', 'AbortError');

    const request = await toWorkerRequest(input, init, path, url);
    const pending = engineRequest(request);
    const aborted = signal
      ? new Promise<never>((_, reject) => signal.addEventListener('abort', () => reject(new DOMException('The operation was aborted.', 'AbortError')), { once: true }))
      : null;
    const response = await (aborted ? Promise.race([pending, aborted]) : pending);

    const responseHeaders = new Headers();
    response.headers.forEach(([key, value]) => responseHeaders.append(key, value));
    // 204/205/304 must not carry a body.
    const nullBody = response.status === 204 || response.status === 205 || response.status === 304;
    let payload: BodyInit | null = nullBody ? null : response.body;
    if (!nullBody && response.body_base64) {
      const binary = atob(response.body);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
      payload = bytes;
    }
    return new Response(request.method === 'HEAD' ? null : payload, {
      status: response.status,
      headers: responseHeaders,
    });
  };
}
