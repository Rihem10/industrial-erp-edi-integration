/*
 * test_web_engine.js — Runs the test catalogue of the web simulator (docs/index.html).
 *
 * The web page has its own JavaScript engine. This script extracts it and checks
 * that every scenario gives the expected result. Scenario IDs are the same as in
 * tests/test_integration.py (T1 to T20), so both implementations stay aligned.
 *
 * Usage (from the project root, no dependency):  node tests/test_web_engine.js
 */
const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'docs', 'index.html'), 'utf8');
const source = html.split('// ENGINE START')[1].split('// ENGINE END')[0];
const { createEngine, TESTS } = new Function(`${source}\nreturn { createEngine, TESTS };`)();

const ids = [...fs.readFileSync(path.join(root, 'tests', 'test_integration.py'), 'utf8').matchAll(/def test_T(\d+)_/g)].map(m => `T${Number(m[1])}`);
const missing = ids.filter(id => !TESTS.some(t => t.id === id));

let failed = missing.length;
for (const test of TESTS) {
  let result;
  try { result = test.run(createEngine()); } catch (error) { result = { ok: false, got: error.message }; }
  if (!result.ok) failed += 1;
  console.log(`${result.ok ? 'PASS' : 'FAIL'}  ${test.id.padEnd(4)} ${test.title} -> ${result.got}`);
}
if (missing.length) console.log(`Missing in the web catalogue: ${missing.join(', ')}`);
console.log(`\n${TESTS.length} web scenarios, ${failed} problem(s).`);
process.exit(failed ? 1 : 0);
