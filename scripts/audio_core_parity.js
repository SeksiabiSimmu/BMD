'use strict';
/**
 * Phase 14 WP5 parity runner: portable JS prototype vs Python golden fixtures.
 * Run: node scripts/audio_core_parity.js
 * Reads tests/fixtures/golden/golden.json + WAVs (by basename only), runs the
 * JS prototype (tests/js/audio_core_portable.js), and writes
 * evaluations/audio-core-parity-report.json inside this repository.
 * Disagreements are listed, never hidden behind tolerances: BPM compared as
 * exact rounded integers, key as exact strings, confidence as absolute diff.
 * Exit code is always 0 — a measurement tool, not a gate; the test suite
 * pins floors derived from the measured report.
 */
const fs = require('fs');
const path = require('path');
const core = require('../tests/js/audio_core_portable');

const ROOT = path.join(__dirname, '..');
const GOLDEN_DIR = path.join(ROOT, 'tests', 'fixtures', 'golden');
const OUT = path.join(ROOT, 'evaluations', 'audio-core-parity-report.json');

const golden = JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, 'golden.json'), 'utf8'));
const rows = [];
for (const c of golden.cases) {
  const safeName = path.basename(c.file);
  if (safeName !== c.file) throw new Error(`unsafe fixture name in golden.json: ${c.file}`);
  const buf = fs.readFileSync(path.join(GOLDEN_DIR, safeName));
  const { samples } = core.readWav16(buf);
  const t0 = process.hrtime.bigint();
  let js = null;
  let error = null;
  let jsConfidence = null;
  let jsAlt = null;
  try {
    if (c.kind === 'bpm') {
      const reading = core.detectWindow(samples);
      js = reading && !reading.gated ? Math.round(reading.bpm) : null;
      jsConfidence = reading ? reading.confidence : 0;
      jsAlt = reading ? reading.altBpm : null;
    } else {
      js = core.detectKey(samples);
    }
  } catch (e) {
    error = String((e && e.message) || e);
  }
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  const row = { id: c.id, kind: c.kind, file: safeName, generation_expected: c.generation_expected, js, ms: Math.round(ms * 10) / 10 };
  if (c.kind === 'bpm') {
    row.python_got = c.python_got;
    row.agree_python = js === c.python_got;
    row.agree_generation = js === c.generation_expected;
    row.confidence_diff = jsConfidence !== null ? Math.abs(jsConfidence - c.python_confidence) : null;
    row.js_alt_bpm = jsAlt;
    row.python_alt_bpm = c.python_alt_bpm;
  } else {
    row.python_fallback_key = c.python_fallback_key;
    row.python_production_key = c.python_production_key;
    row.agree_fallback = js === c.python_fallback_key;
    row.agree_production = js === c.python_production_key;
    row.agree_generation = js === c.generation_expected;
  }
  if (error) row.error = error;
  rows.push(row);
}

const bpmRows = rows.filter((r) => r.kind === 'bpm');
const keyRows = rows.filter((r) => r.kind === 'key');
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const report = {
  generated_by: 'scripts/audio_core_parity.js (portable JS prototype vs Python golden)',
  note: 'JS BPM is single-window (no aggregation/E1); JS key is Goertzel+KK fallback. '
        + 'python_got is the full Python pipeline. Disagreements listed verbatim in rows.',
  bpm: {
    n: bpmRows.length,
    agree_python: bpmRows.filter((r) => r.agree_python).length,
    agree_generation: bpmRows.filter((r) => r.agree_generation).length,
    python_agreement_rate: bpmRows.length ? bpmRows.filter((r) => r.agree_python).length / bpmRows.length : null,
    mean_confidence_diff: mean(bpmRows.map((r) => r.confidence_diff).filter((v) => v !== null)),
    mean_ms: mean(bpmRows.map((r) => r.ms)),
  },
  key: {
    n: keyRows.length,
    agree_fallback: keyRows.filter((r) => r.agree_fallback).length,
    agree_production: keyRows.filter((r) => r.agree_production).length,
    agree_generation: keyRows.filter((r) => r.agree_generation).length,
    mean_ms: mean(keyRows.map((r) => r.ms)),
  },
  rows,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 1));
console.log(`bpm: agree_python=${report.bpm.agree_python}/${report.bpm.n} agree_generation=${report.bpm.agree_generation}/${report.bpm.n} mean_ms=${report.bpm.mean_ms && report.bpm.mean_ms.toFixed(1)} mean_conf_diff=${report.bpm.mean_confidence_diff && report.bpm.mean_confidence_diff.toFixed(4)}`);
console.log(`key: agree_fallback=${report.key.agree_fallback}/${report.key.n} agree_production=${report.key.agree_production}/${report.key.n} agree_generation=${report.key.agree_generation}/${report.key.n} mean_ms=${report.key.mean_ms && report.key.mean_ms.toFixed(1)}`);
for (const r of rows) {
  const disagree = r.kind === 'bpm' ? !r.agree_python : !r.agree_fallback;
  if (disagree) console.log(`DISAGREE ${r.id}: js=${JSON.stringify(r.js)} python=${r.kind === 'bpm' ? r.python_got : r.python_fallback_key} generation=${JSON.stringify(r.generation_expected)}${r.error ? ' error=' + r.error : ''}`);
}
console.log(`report: ${OUT}`);
