#!/usr/bin/env python3
"""Build web/public/python-bundle.zip for the GitHub Pages demo.

The zip holds exactly what the Python engine needs at runtime when it runs in
Pyodide: api/, engine/, pipeline/ (unchanged .py sources), the processed AEP
network bundle, the labor workbook, and the scenario fixture. Tests, raw AEP
archives, private data and caches are left out. The zip is deterministic
(sorted entries, fixed timestamps) so identical sources give identical bytes.

Usage: python scripts/build_pages_bundle.py [--output PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "web" / "public" / "python-bundle.zip"

PACKAGE_DIRS = ("api", "engine", "pipeline")
DATA_FILES = (
    "data/processed/network_bundle.json",
    "data/processed/network.geojson",
    "data/processed/graph_summary.json",
    "data/processed/inventory.json",
    "aep_challenge_hack26/data/Install_Labor_HackOHIO.xlsx",
    "fixtures/scenario_fixture.json",
)
FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def collect(root: Path = ROOT) -> list[Path]:
    files: list[Path] = []
    for package in PACKAGE_DIRS:
        for path in sorted((root / package).rglob("*.py")):
            if "__pycache__" not in path.parts:
                files.append(path)
    for rel in DATA_FILES:
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError(f"bundle input missing: {rel}")
        files.append(path)
    return files


def build(output: Path = DEFAULT_OUTPUT, root: Path = ROOT) -> dict:
    files = collect(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "purpose": "LoadShed Sentinel Pages demo bundle; unpacked into /home/pyodide/app",
        "files": {},
    }
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            rel = path.relative_to(root).as_posix()
            data = path.read_bytes()
            info = zipfile.ZipInfo(rel, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data, compresslevel=9)
            manifest["files"][rel] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()[:16]}
        info = zipfile.ZipInfo("bundle_manifest.json", FIXED_TIME)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        archive.writestr(info, json.dumps(manifest, indent=1, sort_keys=True), compresslevel=9)
    return {"output": str(output), "bytes": output.stat().st_size, "entries": len(files) + 1}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    result = build(args.output)
    print(f"wrote {result['output']} ({result['bytes']:,} bytes, {result['entries']} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
