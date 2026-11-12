import { useEffect, useState, type ReactNode } from 'react';
import { PYODIDE_BASE } from './config.ts';
import { getEngineState, startEngine, subscribeEngine, type EngineState } from './engineClient.ts';

const REPO_URL = 'https://github.com/nave-neptunus/HackOHIO26-LoadShed-Sentinel';

const wrap: React.CSSProperties = {
  position: 'fixed',
  inset: 0,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: '24px',
  background: '#0c0a1d',
  color: '#e8e6f4',
  fontFamily: 'ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif',
  zIndex: 2147483647,
};

const card: React.CSSProperties = { maxWidth: 560, width: '100%', lineHeight: 1.5 };

const STAGES: { id: string; label: string }[] = [
  { id: 'runtime', label: 'Python runtime' },
  { id: 'download', label: 'Download the engine and AEP data' },
  { id: 'packages', label: 'Load FastAPI and Pydantic' },
  { id: 'unpack', label: 'Unpack the engine' },
  { id: 'engine', label: 'Start the API' },
];

export function DemoGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<EngineState>(getEngineState());

  useEffect(() => {
    const unsubscribe = subscribeEngine(setState);
    setState(getEngineState());
    void startEngine();
    return unsubscribe;
  }, []);

  if (state.phase === 'ready') return <>{children}</>;

  if (state.phase === 'failed') {
    return (
      <div style={wrap} role="alert">
        <div style={card}>
          <h1 style={{ fontSize: 20, margin: '0 0 8px' }}>The Python engine did not start</h1>
          <p style={{ margin: '0 0 12px' }}>
            Failed at step "{state.stage}": {state.message}. This demo runs the real Python backend inside your
            browser, so it needs WebAssembly, Web Workers and access to {new URL(PYODIDE_BASE, window.location.href).host}.
          </p>
          <pre style={{ whiteSpace: 'pre-wrap', maxHeight: 180, overflow: 'auto', fontSize: 12, background: '#17142e', padding: 12, borderRadius: 6 }}>
            {state.detail}
          </pre>
          <p style={{ margin: '12px 0 0' }}>
            The full error is in the browser console under "[sentinel-demo]". To run the app locally,
            follow the steps in the <a style={{ color: '#a99bff' }} href={`${REPO_URL}#run-locally`}>README</a>.
          </p>
        </div>
      </div>
    );
  }

  const active = STAGES.findIndex(item => item.id === state.stage);
  return (
    <div style={wrap} role="status" aria-live="polite">
      <div style={card}>
        <h1 style={{ fontSize: 20, margin: '0 0 8px' }}>Starting the Python engine in your browser</h1>
        <p style={{ margin: '0 0 16px' }}>
          First load takes about 10 to 20 seconds. After that the browser cache makes it much faster.
        </p>
        <ol style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 14 }}>
          {STAGES.map((item, index) => (
            <li key={item.id} style={{ opacity: index > active ? 0.45 : 1, padding: '2px 0' }}>
              {index < active ? 'Done' : index === active ? 'Working' : 'Waiting'}: {item.label}
            </li>
          ))}
        </ol>
        <p style={{ margin: '16px 0 0', fontSize: 13, opacity: 0.8 }}>{state.message}</p>
      </div>
    </div>
  );
}
