# LoadShed Sentinel

Trace a simulated outage from the customer's meter to the breaker that feeds it, plan the repair, and tell the household what to do next.

[![CI](https://github.com/nave-neptunus/HackOHIO26-LoadShed-Sentinel/actions/workflows/aep-impact.yml/badge.svg)](https://github.com/nave-neptunus/HackOHIO26-LoadShed-Sentinel/actions/workflows/aep-impact.yml)
[![Pages deploy](https://github.com/nave-neptunus/HackOHIO26-LoadShed-Sentinel/actions/workflows/pages.yml/badge.svg)](https://github.com/nave-neptunus/HackOHIO26-LoadShed-Sentinel/actions/workflows/pages.yml)

**[Live demo](https://nave-neptunus.github.io/HackOHIO26-LoadShed-Sentinel/)** (runs fully in your browser with no server; first load takes about 10 to 20 seconds) · **[Original team repo](https://github.com/zaidkan/LoadShedSentinel-HackOHI-O)**

This repository is a copy of the team's project. The original lives at [zaidkan/LoadShedSentinel-HackOHI-O](https://github.com/zaidkan/LoadShedSentinel-HackOHI-O).

![Overview, operator asset inspection, and supply path walkthrough](docs/media/hero.gif)

Built at HackOHI/O 2026 for the AEP challenge by a four-person team: [@zaidkan](https://github.com/zaidkan) (Zaid Khan), [@ritavdas7](https://github.com/ritavdas7), [@nave-neptunus](https://github.com/nave-neptunus), and one more teammate.

## What it does

![The four views: Overview, Prevention, Operator, Customer](docs/media/composite-views.png)

| View | Purpose |
| --- | --- |
| Overview | Project context and an interactive 3D equipment model |
| Prevention | Equipment evidence and declared risk factors |
| Operator | Scenario selection, source dependencies, diagnosis, crew capabilities, and labor planning |
| Customer | Plain-language service status, household priorities, battery runtime, and notification previews |

## By the numbers

| Measure | Value | Source |
| --- | ---: | --- |
| Source map records across 12 layers | 450,000+ (452,363) | [data inventory](docs/data_inventory.md) |
| Premise paths accepted offline | 117,549 of 117,642 customer rows (99.9%) | [data inventory](docs/data_inventory.md) |
| Equipment nodes in the offline graph | 32,600 | [data inventory](docs/data_inventory.md) |
| Interactive sample | 16 premises, 12 equipment nodes | [data inventory](docs/data_inventory.md) |
| Declared 25-kVA replacement estimate | 8.974 person-hours | [source ledger](docs/source_ledger.md) |
| Backend tests | 140 passed | `python -m pytest -q` |
| Frontend checks | all `npm test` suites pass (exit 0) | `cd web && npm test` |

## How it works

```mermaid
flowchart LR
    A[AEP challenge data] --> B[Offline pipeline]
    B --> C[Dependency graph and labor workbook]
    C --> D[FastAPI engine]
    D --> E[React and Three.js views]
```

The offline pipeline processes the supplied extract into premise-to-breaker dependency paths, and a small anonymized sample ships with the app. The FastAPI engine computes dependencies, diagnosis, crew scheduling, and household energy from that sample, and the React and Three.js frontend renders the results.

The live demo runs this same Python engine in the browser: Pyodide loads the repository's `api/`, `engine/`, and `pipeline/` code inside a Web Worker, and a fetch shim routes the frontend's `/api/*` calls to it.

```mermaid
flowchart LR
    F[React app] -->|fetch /api/*| G[Fetch shim]
    G --> H[Web Worker with Pyodide]
    H --> I[api, engine, pipeline]
```

### Screenshots

![Supply path for the upstream breaker scenario, 16 traced premises](docs/media/operator-supply-path-upstream.png)

Operator supply path under Upstream Breaker Interruption, with 16 traced premises.

![Modeled telemetry with 3D asset inspection](docs/media/operator-telemetry-3d.png)

Operator asset inspection in 3D, beside modeled telemetry for the cutout, thermal state, battery, and comms.

![Household priorities and battery runtime calculator](docs/media/customer-household-plan.png)

Customer household priorities and the battery runtime calculator.

## Honest scope

- The outage is simulated. Scenario status, telemetry, repair authorization, and notification delivery are not live.
- Runtime dependency counts come from a 16-premise, 12-equipment anonymized sample, not a live outage feed or the full utility territory.
- The 117,549 accepted premise paths and 32,600 equipment nodes are offline coverage from the supplied extract. Paths end at circuit breakers; physical substation connectivity remains unknown.
- Diagnosis and planning are rule-based. There is no machine learning or LLM in the engine.
- The declared 25-kVA replacement uses workbook cells C21 and D21 with one 4.5 multiplier: **8.974 person-hours**. Staffing and access assumptions determine the planning range; it is not a utility restoration commitment.
- Facility associations use proximity within the sample. They do not establish an electrical service relationship.
- Customer notifications are previews. No text message, emergency call, utility work order, or field switching action is sent.

See the [data inventory](docs/data_inventory.md), [source ledger](docs/source_ledger.md), and [model reference](docs/models.md).

## Run locally

Requirements: Python 3.11 or later and Node.js 22. Run the backend and frontend in separate terminals.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
cd web
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000). API documentation is available at [localhost:8000/docs](http://localhost:8000/docs). The checked-in sample works without rebuilding the full graph.

## Verify

```bash
python -m pytest -q
```

```bash
cd web
npm test
npm run build
```

The frontend test command runs component, state, routing, and rendering-fallback regressions in Node.js. It does not replace a browser acceptance test. Full-source topology tests require the supplied archives; see [development](docs/development.md).

## Repository layout

```text
api/          HTTP endpoints and response schemas
contracts/    Shared TypeScript contracts
engine/       Diagnosis, dependencies, scheduling, energy, and customer logic
pipeline/     Source ingestion and offline processing
data/         Public sample and aggregate processing metadata
tests/        Backend regression tests
web/          React, TypeScript, Vite, and Three.js application
docs/         Architecture, development, data, and operating notes
docs/media/   README images
```

More: [Getting started](docs/development.md) · [Architecture](docs/architecture.md) · [Operating notes](docs/operations.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Team and credits

Built at HackOHI/O 2026 by [@zaidkan](https://github.com/zaidkan) (Zaid Khan), [@ritavdas7](https://github.com/ritavdas7), [@nave-neptunus](https://github.com/nave-neptunus), and one more teammate. This repository is a copy of the [original team repo](https://github.com/zaidkan/LoadShedSentinel-HackOHI-O). Challenge data and the labor workbook come from the [AEP HackOHI/O 2026 challenge repository](https://github.com/hackohio/aep_challenge_hack26).

## Notices

No license is granted; see [NOTICE.md](NOTICE.md). Third-party and challenge-material attributions are listed there.
