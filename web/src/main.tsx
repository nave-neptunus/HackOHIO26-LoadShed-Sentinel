import React, { Suspense, lazy, useEffect, useState } from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import App from './App';

// Static GitHub Pages build only: serve /api/* from the Python engine in the browser.
// Dynamic imports keep all demo code out of the normal build and local dev bundle.
// __STATIC_DEMO__ is a build-time constant from vite.config.ts (VITE_STATIC_DEMO=1).
declare const __STATIC_DEMO__: boolean | undefined;
const STATIC_DEMO = typeof __STATIC_DEMO__ !== 'undefined' && __STATIC_DEMO__ === true;

const SentinelPreviewPage = lazy(() => import('./pages/SentinelPreviewPage'));

const PREVIEW_HASH = '#/sentinel';

function Root() {
  const [hash, setHash] = useState(() => window.location.hash);

  useEffect(() => {
    const onHashChange = () => setHash(window.location.hash);
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  if (hash === PREVIEW_HASH) {
    return (
      <Suspense fallback={null}>
        <SentinelPreviewPage />
      </Suspense>
    );
  }
  return <App />;
}

async function start() {
  let element = <Root />;
  if (STATIC_DEMO) {
    const [{ installDemoFetch }, { DemoGate }] = await Promise.all([
      import('./demo/installDemoFetch'),
      import('./demo/DemoGate'),
    ]);
    installDemoFetch();
    element = <DemoGate>{element}</DemoGate>;
  }
  ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode>{element}</React.StrictMode>);
}

void start();
