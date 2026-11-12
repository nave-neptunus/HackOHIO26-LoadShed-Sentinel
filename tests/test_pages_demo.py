"""GitHub Pages demo: the browser bundle and the ASGI dispatcher.

These tests never load Pyodide (see web/scripts/verify-pyodide-node.mjs for
that). They prove the two things that can be proven in CPython:

  1. python-bundle.zip contains every first-party module api.main reaches, and
     the engine runs from an unpacked copy of it with the repository off sys.path.
  2. The exact dispatcher module the browser worker loads, with its threadpool
     shim, returns the same status, headers and body as FastAPI TestClient for
     every endpoint the frontend uses.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIRST_PARTY = {"api", "engine", "pipeline"}
# Third-party distributions Pyodide provides (pydantic arrives with fastapi).
PYODIDE_THIRD_PARTY = {"fastapi", "pydantic", "starlette"}


def _load_script(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bundle(tmp_path_factory) -> Path:
    builder = _load_script("build_pages_bundle")
    out = tmp_path_factory.mktemp("bundle") / "python-bundle.zip"
    builder.build(out)
    return out


def _module_file(name: str) -> Path | None:
    parts = name.split(".")
    base = ROOT.joinpath(*parts)
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    if base.is_dir():  # namespace package such as pipeline/
        return base
    return None


def _imports(path: Path, module_name: str):
    """Yield (absolute module name) for every import in the file, at any depth."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = module_name.rsplit(".", 1)[0] if path.name != "__init__.py" else module_name
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                anchor = package.split(".")
                anchor = anchor[: len(anchor) - (node.level - 1)]
                base = ".".join(anchor + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            yield base
            for alias in node.names:  # `from engine import crew` may name a submodule
                if _module_file(f"{base}.{alias.name}"):
                    yield f"{base}.{alias.name}"


def _walk_imports(entry: str):
    seen: dict[str, Path] = {}
    third_party: set[str] = set()
    queue = [entry]
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        path = _module_file(name)
        if path is None:
            continue
        seen[name] = path
        # Importing a.b.c also imports its parent packages.
        for i in range(1, len(name.split("."))):
            queue.append(".".join(name.split(".")[:i]))
        if path.is_dir():
            continue
        for imported in _imports(path, name):
            top = imported.split(".")[0]
            if top in FIRST_PARTY:
                queue.append(imported)
            elif top not in sys.stdlib_module_names and top != "__future__":
                third_party.add(top)
    return seen, third_party


def test_bundle_contains_every_module_reached_from_api_main(bundle):
    reached, third_party = _walk_imports("api.main")
    assert {"api.main", "api.schemas", "engine.scenarios", "engine.aep_impact", "pipeline.import_labor"} <= set(reached)
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
    missing = sorted(
        str(path.relative_to(ROOT)) for path in reached.values() if path.is_file() and path.relative_to(ROOT).as_posix() not in names
    )
    assert not missing, f"modules imported by api.main but absent from python-bundle.zip: {missing}"
    # Anything third-party must be something the Pyodide distribution ships.
    assert third_party <= PYODIDE_THIRD_PARTY, f"unexpected third-party imports: {sorted(third_party - PYODIDE_THIRD_PARTY)}"


def test_bundle_has_runtime_data_and_no_junk(bundle):
    with zipfile.ZipFile(bundle) as archive:
        names = set(archive.namelist())
    assert "data/processed/network_bundle.json" in names
    assert "aep_challenge_hack26/data/Install_Labor_HackOHIO.xlsx" in names
    assert not [n for n in names if "__pycache__" in n or n.startswith(("tests/", "aep_challenge_hack26/data/raw"))]
    assert not [n for n in names if "private" in n]
    assert bundle.stat().st_size < 400_000


def test_bundle_is_deterministic(tmp_path):
    builder = _load_script("build_pages_bundle")
    builder.build(tmp_path / "a.zip")
    builder.build(tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()


def test_every_module_api_main_loads_is_in_the_bundle(bundle, tmp_path):
    """Dynamic cross-check: import api.main from the unpacked bundle only."""
    app_dir = tmp_path / "app"
    with zipfile.ZipFile(bundle) as archive:
        archive.extractall(app_dir)
    code = (
        "import sys, json; sys.path.insert(0, sys.argv[1]);"
        "import api.main;"
        "mods = sorted(n for n in sys.modules if n.split('.')[0] in ('api','engine','pipeline'));"
        "files = sorted(getattr(sys.modules[n], '__file__', None) or '' for n in mods);"
        "print(json.dumps({'mods': mods, 'files': files}))"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code, str(app_dir)], capture_output=True, text=True, check=True)
    loaded = json.loads(out.stdout)
    assert "engine.scenarios" in loaded["mods"]
    for file in filter(None, loaded["files"]):
        assert Path(file).is_relative_to(app_dir), f"{file} was not loaded from the bundle"


def test_dispatcher_matches_testclient_for_every_frontend_endpoint(bundle, tmp_path):
    parity = _load_script("pages_demo_parity")
    app_dir = tmp_path / "app"
    with zipfile.ZipFile(bundle) as archive:
        archive.extractall(app_dir)
    expected, actual = tmp_path / "expected.json", tmp_path / "actual.json"
    script = str(ROOT / "scripts" / "pages_demo_parity.py")
    # Separate processes: the TestClient run must not see the dispatcher's shim.
    subprocess.run([sys.executable, script, "expected", str(expected)], check=True, capture_output=True, text=True, cwd=ROOT)
    subprocess.run(
        [sys.executable, "-I", script, "dispatch", str(expected), str(actual), "--app-dir", str(app_dir)],
        check=True, capture_output=True, text=True,
    )
    data = json.loads(expected.read_text())
    names = " | ".join(r["name"] for r in data["requests"])
    for needle in ("scenarios", "current", "customer snapshot", "aep assets", "aep source", "topology lookup #1",
                   "topology geojson", "select insufficient_evidence", "advance crew_size", "reset", "battery runtime", "preparedness"):
        assert needle in names
    failures = parity.compare(data, json.loads(actual.read_text()))
    assert failures == 0


def test_threadpool_shim_patches_every_binding(tmp_path):
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import sentinel_dispatch as d; names = d.install_threadpool_shim();"
        "import fastapi.routing, fastapi.concurrency, starlette.concurrency;"
        "assert fastapi.routing.run_in_threadpool is fastapi.concurrency.run_in_threadpool is starlette.concurrency.run_in_threadpool;"
        "import api.main; assert api.main.run_in_threadpool is fastapi.concurrency.run_in_threadpool;"
        "import inspect; assert inspect.iscoroutinefunction(api.main.run_in_threadpool);"
        "print(len(names))"
    )
    env_path = str(ROOT / "web" / "src" / "demo")
    out = subprocess.run([sys.executable, "-c", code, env_path], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stderr
