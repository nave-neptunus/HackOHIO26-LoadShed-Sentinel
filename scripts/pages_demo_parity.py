#!/usr/bin/env python3
"""Parity check for the GitHub Pages demo dispatcher.

Every endpoint the frontend calls is exercised twice:

  expected  FastAPI TestClient against api.main, no shim (the real server path).
  actual    web/src/demo/sentinel_dispatch.py (the exact module the browser
            worker loads) with its threadpool shim, running from an unpacked
            copy of python-bundle.zip so the bundle is proven self-sufficient.
            The Node harness (web/scripts/verify-pyodide-node.mjs) produces the
            same "actual" file from real Pyodide.

Then status, headers and body are compared request by request.

Subcommands:
  expected OUT.json                       build the request list and run TestClient
  dispatch REQS.json OUT.json --app-dir D run the dispatcher (run with python -I)
  compare EXPECTED.json ACTUAL.json       print a table, exit 1 on any mismatch
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLUE_DIR = ROOT / "web" / "src" / "demo"
SID = "parity-session"
JSON_CT = "application/json"
UUID_KEYS = {"session_id"}


def _headers(extra: dict | None = None, session: bool = True) -> list[list[str]]:
    out = []
    if session:
        out.append(["x-session-id", SID])
    for key, value in (extra or {}).items():
        out.append([key.lower(), value])
    return out


class Recorder:
    """Builds the request list while running it on a scratch TestClient, so later
    requests can use tokens and revisions returned by earlier ones."""

    def __init__(self):
        from fastapi.testclient import TestClient

        from api.main import app

        self.client = TestClient(app)
        self.requests: list[dict] = []

    def call(self, name, method, path, query="", body=None, headers=None, session=True, raw_body=None):
        hdrs = _headers(headers, session)
        text = raw_body if raw_body is not None else (None if body is None else json.dumps(body))
        if text is not None:
            hdrs.append(["content-type", JSON_CT])
        self.requests.append({"name": name, "method": method, "path": path, "query": query, "headers": hdrs, "body": text})
        url = path + ("?" + query if query else "")
        response = self.client.request(method, url, content=text, headers={k: v for k, v in hdrs})
        return response


def build_requests() -> list[dict]:
    r = Recorder()
    r.call("health", "GET", "/api/health")
    scenarios = r.call("scenarios", "GET", "/api/scenarios").json()
    current = r.call("current", "GET", "/api/scenario/current").json()
    r.call("customer snapshot", "GET", "/api/customer/snapshot")
    assets = r.call("aep assets", "GET", "/api/aep/assets").json()
    r.call("aep source", "GET", "/api/aep/source")
    premises = current["affected_premise_tokens"]
    for i, premise in enumerate(premises[:3]):
        r.call(f"topology lookup #{i + 1}", "GET", "/api/topology/lookup", f"premise_id={premise}")
    r.call("topology lookup unknown premise", "GET", "/api/topology/lookup", "premise_id=PREM-DOES-NOT-EXIST")
    r.call("topology lookup missing param (422)", "GET", "/api/topology/lookup")
    r.call("topology geojson", "GET", "/api/topology/geojson")

    for item in scenarios:
        sid = item["id"]
        r.call(f"select {sid}", "POST", "/api/scenario/select", body={"scenario_id": sid})
        r.call(f"current after select {sid}", "GET", "/api/scenario/current")
        r.call(f"customer after select {sid}", "GET", "/api/customer/snapshot")
    for asset in assets[:3]:
        r.call(f"select local_protection asset {asset['asset_token'][-6:]}", "POST", "/api/scenario/select",
               body={"scenario_id": "local_protection", "asset_token": asset["asset_token"]})
        r.call("current after asset select", "GET", "/api/scenario/current")
    breaker = next(a for a in assets if a["kind"] == "CIRCUIT_BREAKER")
    r.call("select upstream_feeder breaker crew 7 access 12", "POST", "/api/scenario/select",
           body={"scenario_id": "upstream_feeder", "asset_token": breaker["asset_token"], "crew_size": 7, "access_hours": 12})
    r.call("select unknown scenario (400)", "POST", "/api/scenario/select", body={"scenario_id": "nope"})
    r.call("select unknown asset (400)", "POST", "/api/scenario/select", body={"scenario_id": "local_protection", "asset_token": "ASSET-NOPE"})
    r.call("select crew_size 0 (400)", "POST", "/api/scenario/select", body={"scenario_id": "local_protection", "crew_size": 0})
    r.call("select extra field (422)", "POST", "/api/scenario/select", body={"scenario_id": "local_protection", "bogus": 1})
    r.call("select malformed json (422)", "POST", "/api/scenario/select", raw_body="{not json")

    # Back to a known scenario, then walk the advance paths the operator UI uses.
    cur = r.call("select local_protection (for advance)", "POST", "/api/scenario/select", body={"scenario_id": "local_protection"}).json()
    r.call("advance crew_size 5", "POST", "/api/scenario/advance", body={"crew_size": 5})
    r.call("advance crew_size 12 access 6", "POST", "/api/scenario/advance", body={"crew_size": 12, "access_hours": 6})
    r.call("advance access list", "POST", "/api/scenario/advance", body={"access_hours": [2, 4, 8]})
    r.call("advance access list unordered (400)", "POST", "/api/scenario/advance", body={"access_hours": [8, 4, 2]})
    r.call("advance crew_size 101 (400)", "POST", "/api/scenario/advance", body={"crew_size": 101})
    r.call("advance status UNDER_REVIEW", "POST", "/api/scenario/advance", body={"status": "UNDER_REVIEW"})
    r.call("advance status bogus (400)", "POST", "/api/scenario/advance", body={"status": "BOGUS"})
    r.call("advance cutout bogus (400)", "POST", "/api/scenario/advance", body={"cutout_status": "BOGUS"})
    r.call("advance cutout CLOSED", "POST", "/api/scenario/advance", body={"cutout_status": "CLOSED"})
    r.call("advance extra field (422)", "POST", "/api/scenario/advance", body={"nope": True})
    r.call("advance incident mismatch (409)", "POST", "/api/scenario/advance", body={"incident_id": "INC-OTHER"})
    r.call("advance revision conflict (409)", "POST", "/api/scenario/advance", body={"expected_revision": 9999})
    r.call("advance RESTORED blocked (400)", "POST", "/api/scenario/advance", body={"status": "RESTORED"})
    r.call("advance unknown task (400)", "POST", "/api/scenario/advance", body={"completed_task_ids": ["not_a_task"]})
    r.call("advance RESTORED with demo authorization", "POST", "/api/scenario/advance",
           body={"status": "RESTORED", "action": "record_demo_authorization", "incident_id": cur["incident_id"]})
    r.call("current after restore", "GET", "/api/scenario/current")
    r.call("customer after restore", "GET", "/api/customer/snapshot")
    r.call("reset", "POST", "/api/scenario/reset")
    r.call("current after reset", "GET", "/api/scenario/current")

    r.call("battery runtime", "POST", "/api/customer/battery-runtime",
           body={"capacity_wh": 1200, "usable_fraction": 0.85, "device_w": 150, "inverter_efficiency": 0.9, "reserve_margin_pct": 0.2})
    r.call("battery runtime defaults", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500, "device_w": 60})
    r.call("battery runtime zero load", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500, "device_w": 0})
    r.call("battery usable_fraction 2 (400)", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500, "device_w": 60, "usable_fraction": 2})
    r.call("battery efficiency 0.1 (400)", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500, "device_w": 60, "inverter_efficiency": 0.1})
    r.call("battery negative load (400)", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500, "device_w": -1})
    r.call("battery missing field (422)", "POST", "/api/customer/battery-runtime", body={"capacity_wh": 500})
    r.call("preparedness defaults", "POST", "/api/customer/preparedness", body={})
    r.call("preparedness medical", "POST", "/api/customer/preparedness", body={
        "refrigerated_medication": True, "life_critical_medical_device": True, "medical_device_notes": "oxygen concentrator",
        "mobility_accessibility_needs": True, "sump_pump": True, "backup_battery_available": True,
        "battery_capacity_wh": 2000, "battery_usable_pct": 0.8, "essential_load_w": 250})
    r.call("preparedness wrong type (422)", "POST", "/api/customer/preparedness", body={"battery_capacity_wh": "lots"})

    r.call("new session", "POST", "/api/session/new", session=False)
    r.call("unknown route (404)", "GET", "/api/does-not-exist")
    r.call("wrong method (405)", "DELETE", "/api/scenarios")
    r.call("CORS simple request", "GET", "/api/scenarios", headers={"origin": "https://nave-neptunus.github.io"})
    r.call("CORS preflight", "OPTIONS", "/api/scenario/select", headers={
        "origin": "https://nave-neptunus.github.io", "access-control-request-method": "POST",
        "access-control-request-headers": "content-type,x-session-id"})
    return r.requests


def _normalize(entry: dict) -> dict:
    body = entry["body"]
    try:
        parsed = json.loads(body)
    except (TypeError, ValueError):
        parsed = body
    if isinstance(parsed, dict):
        for key in UUID_KEYS & parsed.keys():
            parsed[key] = "<uuid>"
    headers = sorted((k.lower(), v) for k, v in entry["headers"])
    return {"status": entry["status"], "headers": headers, "body": parsed}


def run_testclient(requests: list[dict]) -> list[dict]:
    from fastapi.testclient import TestClient

    from api.main import app

    client = TestClient(app)
    out = []
    for req in requests:
        url = req["path"] + ("?" + req["query"] if req["query"] else "")
        resp = client.request(req["method"], url, content=req["body"], headers={k: v for k, v in req["headers"]})
        out.append({"status": resp.status_code, "headers": [[k, v] for k, v in resp.headers.items()], "body": resp.text})
    return out


def run_dispatcher(requests: list[dict]) -> list[dict]:
    import asyncio

    import sentinel_dispatch

    async def go():
        await sentinel_dispatch.boot()
        results = []
        for req in requests:
            raw = await sentinel_dispatch.handle(json.dumps({k: req[k] for k in ("method", "path", "query", "headers", "body")}))
            results.append(json.loads(raw))
        return results

    return asyncio.run(go())


def compare(expected: dict, actual: list[dict], ignore_headers: frozenset = frozenset()) -> int:
    rows, failures = [], 0
    for req, want, got in zip(expected["requests"], expected["responses"], actual):
        a, b = _normalize(want), _normalize(got)
        for side in (a, b):
            side["headers"] = [h for h in side["headers"] if h[0] not in ignore_headers]
        problems = []
        if a["status"] != b["status"]:
            problems.append(f"status {a['status']} vs {b['status']}")
        if a["headers"] != b["headers"]:
            problems.append("headers differ")
        if a["body"] != b["body"]:
            problems.append("body differs")
        failures += bool(problems)
        rows.append((req["name"], req["method"], req["path"], a["status"], b["status"], "OK" if not problems else "; ".join(problems)))
    if len(actual) != len(expected["requests"]):
        failures += 1
        rows.append(("response count", "", "", len(expected["requests"]), len(actual), "MISMATCH"))
    width = max(len(r[0]) for r in rows)
    print(f"{'request':<{width}}  method  expected  actual  result")
    for name, method, _path, a, b, result in rows:
        print(f"{name:<{width}}  {method:<6}  {a!s:<8}  {b!s:<6}  {result}")
    print(f"\n{len(rows) - failures}/{len(rows)} requests identical (status, headers, body)")
    return 1 if failures else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("expected"); p.add_argument("out", type=Path)
    p = sub.add_parser("dispatch"); p.add_argument("requests", type=Path); p.add_argument("out", type=Path)
    p.add_argument("--app-dir", type=Path, required=True)
    p = sub.add_parser("compare"); p.add_argument("expected", type=Path); p.add_argument("actual", type=Path)
    p.add_argument("--ignore-headers", default="", help="comma separated header names to skip (library-version drift such as vary)")
    args = parser.parse_args(argv)

    if args.cmd == "expected":
        sys.path.insert(0, str(ROOT))
        requests = build_requests()
        # Fresh process state for the recorded run: rebuild the app's session by
        # replaying on a new TestClient after clearing sessions.
        import api.main as main_module
        main_module._sessions.clear()
        responses = run_testclient(requests)
        args.out.write_text(json.dumps({"requests": requests, "responses": responses}, indent=1))
        print(f"wrote {len(requests)} requests to {args.out}")
        return 0
    if args.cmd == "dispatch":
        sys.path.insert(0, str(args.app_dir))
        sys.path.insert(0, str(GLUE_DIR))
        data = json.loads(args.requests.read_text())
        out = run_dispatcher(data["requests"])
        args.out.write_text(json.dumps(out))
        return 0
    data = json.loads(args.expected.read_text())
    ignore = frozenset(h.strip().lower() for h in args.ignore_headers.split(",") if h.strip())
    return compare(data, json.loads(args.actual.read_text()), ignore)


if __name__ == "__main__":
    sys.exit(main())
