"""ASGI-level dispatcher for the static GitHub Pages demo.

The browser build runs the repository's real FastAPI app (api.main) inside
Pyodide. This module is the only glue. It is loaded verbatim by the Web Worker
(web/src/demo/pyodideWorker.ts) and, unchanged, by the CPython parity test
(tests/test_pages_demo_parity.py), so what is verified here is what ships.

Responsibilities:
  1. install_threadpool_shim(): Pyodide has no threads, so every place FastAPI
     or Starlette would hop to a worker thread runs the function inline instead.
  2. boot(): shim, import api.main, warm the AEP source, report versions.
  3. handle(): build an ASGI http scope, run it through the full app (CORS
     middleware, routing, validation, exception handlers, response models) and
     return status, headers and body. Nothing is re-implemented, so status codes
     and bodies are produced by the same code as the real server.

Nothing in api/, engine/ or pipeline/ is modified.
"""
from __future__ import annotations

import base64
import importlib
import json
import sys

_APP = None
_SHIM_INSTALLED = False


def install_threadpool_shim() -> list[str]:
    """Run thread-offloaded callables inline. Returns the names it patched.

    Must run before api.main is imported, because api.main does
    `from fastapi.concurrency import run_in_threadpool` and binds the name at
    import time. It patches every already-imported module that holds a
    reference, so it is also correct for newer FastAPI layouts.
    """
    global _SHIM_INSTALLED
    patched: list[str] = []

    async def run_in_threadpool(func, *args, **kwargs):  # noqa: D401
        return func(*args, **kwargs)

    async def run_sync(func, *args, abandon_on_cancel=False, cancellable=None, limiter=None):
        return func(*args)

    # Import the modules first so their module-level bindings exist.
    import anyio.to_thread
    import fastapi.concurrency
    import fastapi.routing
    import starlette.concurrency
    import starlette.routing

    originals = {
        id(fastapi.concurrency.run_in_threadpool),
        id(starlette.concurrency.run_in_threadpool),
    }
    for name, module in list(sys.modules.items()):
        if module is None or not name.startswith(("fastapi", "starlette", "api")):
            continue
        current = getattr(module, "run_in_threadpool", None)
        if current is not None and (id(current) in originals or current is run_in_threadpool):
            setattr(module, "run_in_threadpool", run_in_threadpool)
            patched.append(f"{name}.run_in_threadpool")
    anyio.to_thread.run_sync = run_sync
    patched.append("anyio.to_thread.run_sync")
    _SHIM_INSTALLED = True
    return patched


def _versions() -> dict:
    out = {"python": sys.version.split()[0]}
    from importlib import metadata

    for dist in ("fastapi", "starlette", "pydantic", "pydantic_core", "anyio"):
        try:
            out[dist] = metadata.version(dist)
        except Exception as exc:  # pragma: no cover - diagnostic only
            out[dist] = f"unavailable ({exc!r})"
    return out


def get_app():
    global _APP
    if _APP is None:
        if not _SHIM_INSTALLED:
            install_threadpool_shim()
        _APP = importlib.import_module("api.main").app
    return _APP


async def _asgi_call(method: str, path: str, query: str, headers, body: bytes) -> dict:
    app = get_app()
    raw_headers = [(str(k).lower().encode("latin-1"), str(v).encode("latin-1")) for k, v in headers]
    if body and not any(k == b"content-length" for k, _ in raw_headers):
        raw_headers.append((b"content-length", str(len(body)).encode("ascii")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1", "replace"),
        "root_path": "",
        "query_string": query.encode("latin-1", "replace"),
        "headers": raw_headers,
        "client": ("127.0.0.1", 0),
        "server": ("sentinel.local", 80),
    }
    sent_request = False
    started: dict = {}
    chunks: list[bytes] = []

    async def receive():
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.start":
            started["status"] = message["status"]
            started["headers"] = [
                [k.decode("latin-1"), v.decode("latin-1")] for k, v in message.get("headers", [])
            ]
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return {"status": started.get("status", 500), "headers": started.get("headers", []), "body": b"".join(chunks)}


async def dispatch(method: str, path: str, query: str = "", headers=(), body: bytes = b"") -> dict:
    """Run one request. Returns {status, headers, body(bytes)}."""
    return await _asgi_call(method, path, query, headers, body)


async def handle(request_json: str) -> str:
    """Worker entry point. JSON in, JSON out (keeps the JS/Python boundary trivial).

    request: {method, path, query, headers: [[k, v]...], body: str | null}
    response: {status, headers: [[k, v]...], body: str, body_base64: bool}
    """
    req = json.loads(request_json)
    body = (req.get("body") or "").encode("utf-8")
    try:
        result = await dispatch(req["method"], req["path"], req.get("query", ""), req.get("headers", []), body)
    except Exception as exc:  # the real server would answer 500; keep that contract
        payload = json.dumps({"detail": "Internal Server Error"})
        return json.dumps(
            {
                "status": 500,
                "headers": [["content-type", "application/json"]],
                "body": payload,
                "body_base64": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
        )
    raw = result["body"]
    try:
        text, is_b64 = raw.decode("utf-8"), False
    except UnicodeDecodeError:
        text, is_b64 = base64.b64encode(raw).decode("ascii"), True
    return json.dumps(
        {"status": result["status"], "headers": result["headers"], "body": text, "body_base64": is_b64}
    )


async def boot() -> str:
    """Install shims, import the app, warm the AEP source. Returns a JSON report.

    Raises with a message that names the failing step, so the worker can show
    and log something actionable.
    """
    report: dict = {"versions": _versions()}
    report["patched"] = install_threadpool_shim()
    try:
        get_app()
    except Exception as exc:
        raise RuntimeError(f"importing api.main failed: {type(exc).__name__}: {exc}") from exc
    report["versions"] = _versions()
    probe = await dispatch("GET", "/api/aep/source")
    report["probe_status"] = probe["status"]
    if probe["status"] != 200:
        raise RuntimeError(
            "GET /api/aep/source returned %s during boot: %s"
            % (probe["status"], probe["body"][:300].decode("utf-8", "replace"))
        )
    return json.dumps(report)
