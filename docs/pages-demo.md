# Pages demo: the Python engine in the browser

The GitHub Pages site has no server. Pyodide (CPython compiled to WebAssembly)
runs in a Web Worker and loads the repository's own `api/`, `engine/` and
`pipeline/` code plus the AEP data. In the demo build (`VITE_STATIC_DEMO=1`) a
fetch wrapper sends every `/api/*` call to the worker. Local development and the
normal build are unchanged.

## Pinned versions

| Component | Version | Source |
| --- | --- | --- |
| Pyodide | 0.29.5 (Python 3.13.2) | jsDelivr, `https://cdn.jsdelivr.net/pyodide/v0.29.5/full/` |
| fastapi | 0.116.1 | Pyodide's own package index |
| starlette | 0.47.2 | Pyodide's own package index |
| pydantic / pydantic_core | 2.12.5 / 2.41.5 | Pyodide's own package index |
| anyio | 4.9.0 | Pyodide's own package index |

Why these. `pydantic_core` is a compiled module, so it can only come from a
Pyodide build, and each `pydantic` release needs one exact `pydantic_core`. The
safest way to avoid a mismatch is to take fastapi, starlette, pydantic and
anyio from the same Pyodide release instead of installing a newer fastapi from
PyPI with micropip. Newer fastapi releases also add dependencies Pyodide does
not ship. Pyodide 0.29.5 is the `stable-0.29` line; it keeps Python 3.13, which
matches local development.

This is a different fastapi and starlette than `requirements.txt` pins for the
server (0.162.0 and a newer starlette). The repository test suite passes on both
sets, and the parity check below runs the real API against the Pyodide set. The
only observed difference is the `Vary` and CORS response headers on requests
that carry an `Origin` header, which the same-origin site never sends.

To change the pin, edit `web/src/demo/config.ts` (version and `EXPECTED_VERSIONS`),
read the new `pyodide-lock.json` for the bundled pydantic, and re-run the checks.

## Why threads are shimmed

Pyodide cannot start threads. FastAPI runs sync endpoints through
`run_in_threadpool`, which fails with `can't start new thread`.
`web/src/demo/sentinel_dispatch.py` replaces every binding of it (and anyio's
`to_thread.run_sync`) with a function that calls the endpoint inline, before
`api.main` is imported. Nothing in `api/`, `engine/` or `pipeline/` changes.
Requests are run through the real ASGI app, so validation, status codes and
response models are the server's own.

## Verifying

- `python -m pytest -q tests/test_pages_demo.py` checks that `python-bundle.zip`
  holds every module `api.main` imports and compares the dispatcher with
  FastAPI `TestClient` for every endpoint the frontend uses.
- `web/scripts/verify-pyodide-node.mjs` runs the same boot code and dispatcher on
  real Pyodide in Node, using an extracted `pyodide-0.29.5.tar.bz2` from the
  Pyodide GitHub release. Its output is compared with
  `scripts/pages_demo_parity.py compare`.
- A browser run needs `VITE_PYODIDE_BASE` pointing at a local copy of that
  distribution if `cdn.jsdelivr.net` is unreachable.

## Routing

Routes are path based (`/operator`), so the Pages build reads and writes paths
under the repo base. `web/public/404.html` and a small script in
`web/index.html` restore deep links such as `/HackOHIO26-LoadShed-Sentinel/operator`
after a refresh. A deep link logs one 404 for the document in the browser
console; this is how GitHub Pages serves `404.html`.
