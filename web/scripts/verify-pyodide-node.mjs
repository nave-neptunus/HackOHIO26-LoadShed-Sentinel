#!/usr/bin/env node
// Runs the Pages demo engine on real Pyodide in Node, using the same boot code
// (src/demo/engineBoot.ts) and the same dispatcher module the browser worker
// uses, and replays a request list produced by scripts/pages_demo_parity.py.
//
//   node scripts/verify-pyodide-node.mjs --dist /path/to/pyodide-dist \
//        --requests expected.json --out actual.json
//
// --dist is an extracted Pyodide 0.29.5 release (pyodide-0.29.5.tar.bz2 from
// github.com/pyodide/pyodide/releases). Needs Node >= 22.18 (type stripping).
import { readFile, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';

const here = fileURLToPath(new URL('.', import.meta.url));
const webRoot = resolve(here, '..');
const { values } = parseArgs({
  options: {
    dist: { type: 'string' },
    requests: { type: 'string' },
    out: { type: 'string' },
    bundle: { type: 'string', default: join(webRoot, 'public/python-bundle.zip') },
    dispatch: { type: 'string', default: join(webRoot, 'src/demo/sentinel_dispatch.py') },
  },
});
if (!values.dist || !values.requests || !values.out) {
  console.error('usage: verify-pyodide-node.mjs --dist DIR --requests FILE --out FILE [--bundle ZIP]');
  process.exit(2);
}

const { bootEngine, EngineBootError } = await import(pathToFileURL(join(webRoot, 'src/demo/engineBoot.ts')).href);
const dist = resolve(values.dist);
const { loadPyodide } = await import(pathToFileURL(join(dist, 'pyodide.mjs')).href);

const t0 = Date.now();
const pyodide = await loadPyodide({ indexURL: dist + '/' });
console.log(`Pyodide ${pyodide.version} loaded in ${Date.now() - t0} ms`);

let result;
try {
  result = await bootEngine({
    pyodide,
    bundle: new Uint8Array(await readFile(values.bundle)),
    dispatchSource: await readFile(values.dispatch, 'utf8'),
    onStatus: (stage, message) => console.log(`  [${stage}] ${message}`),
  });
} catch (error) {
  if (error instanceof EngineBootError) console.error(`BOOT FAILED at ${error.stage}: ${error.message}\n${error.detail}`);
  else console.error(error);
  process.exit(1);
}
console.log('boot report:', JSON.stringify(result.report));

const { requests } = JSON.parse(await readFile(values.requests, 'utf8'));
const responses = [];
const t1 = Date.now();
for (const req of requests) {
  const payload = { method: req.method, path: req.path, query: req.query, headers: req.headers, body: req.body };
  responses.push(JSON.parse(await result.handle(JSON.stringify(payload))));
}
console.log(`${requests.length} requests in ${Date.now() - t1} ms`);
await writeFile(values.out, JSON.stringify(responses));
