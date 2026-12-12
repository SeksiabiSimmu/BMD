'use strict';
/**
 * Phase 15 WP6 (JS side): portable prototype vs Python on REAL persistent tracks.
 * Run after scripts/phase15_real_parity.py:
 *   node scripts/phase15_real_parity.js
 * Reads %TEMP%/bmd-phase15-parity/python_results.json + raw/*.f32 (first segment
 * per track, float32le @8000Hz), runs tests/js/audio_core_portable.js, and
 * writes evaluations/real-audio-parity-report.json inside this repository.
 * Measures runtime agreement only — no human labels exist, so no accuracy claim.
 * Disagreements are listed verbatim; tolerances are never widened post hoc.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const core = require('../tests/js/audio_core_portable');

const ROOT = path.join(__dirname, '..');
const EXPORT_DIR = path.join(os.tmpdir(), 'bmd-phase15-parity');
const OUT = path.join(ROOT, 'evaluations', 'real-audio-parity-report.json');

const doc = JSON.parse(fs.readFileSync(path.join(EXPORT_DIR, 'python_results.json'), 'utf8'));
const rows = [];
for (const r of doc.rows) {
  if (r.error) {
    rows.push({ track_id: r.track_id, genre: r.genre, error: r.error });
    continue;
  }
  const safeName = path.basename(r.first_segment_file);
  const buf = fs.readFileSync(path.join(EXPORT_DIR, 'raw', safeName));
  const samples = new Float32Array(buf.length / 4);
  for (let i = 0; i < samples.length; i++) samples[i] = buf.readFloatLE(i * 4);
  const t0 = process.hrtime.bigint();
  const reading = core.detectWindow(samples);
  const jsBpm = reading && !reading.gated ? Math.round(reading.bpm) : null;
  // Identical-input comparator: first 30 s window only (Python slices 50 s
  // segments into 30 s windows and aggregates; JS reads one whole segment).
  const win30 = core.detectWindow(samples.slice(0, 240000));
  const jsWin30Bpm = win30 && !win30.gated ? Math.round(win30.bpm) : null;
  const jsKey = core.detectKey(samples);
  const ms = Number(process.hrtime.bigint() - t0) / 1e6;
  rows.push({
    track_id: r.track_id,
    genre: r.genre,
    python_production_bpm: r.python_production_bpm,
    python_window_bpm: r.python_window_bpm,
    js_bpm: jsBpm,
    bpm_agree_window: jsBpm === r.python_window_bpm,
    bpm_agree_production: jsBpm === r.python_production_bpm,
    js_win30_bpm: jsWin30Bpm,
    python_first30_window_bpm: r.python_first30_window_bpm,
    bpm_agree_win30: jsWin30Bpm === r.python_first30_window_bpm,
    python_production_key: r.python_production_key,
    python_fallback_key: r.python_fallback_key,
    js_key: jsKey,
    key_agree_fallback: jsKey === r.python_fallback_key,
    key_agree_production: jsKey === r.python_production_key,
    n_segments: r.n_segments,
    python_ms: r.python_ms,
    js_ms: Math.round(ms * 10) / 10,
  });
}
const ok = rows.filter((r) => !r.error);
const count = (pred) => ok.filter(pred).length;
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const report = {
  generated_by: 'scripts/phase15_real_parity.js + scripts/phase15_real_parity.py',
  note: 'Real-audio Python↔JS agreement on first decoded segments. JS is single-window/'
        + 'Goertzel; Python production is multi-window+E1/HPCP. No human labels exist: '
        + 'this measures runtime parity, NOT detection accuracy.',
  n_tracks: doc.n_tracks,
  n_scored: ok.length,
  n_decode_failed: rows.length - ok.length,
  bpm: {
    agree_window: count((r) => r.bpm_agree_window),
    agree_production: count((r) => r.bpm_agree_production),
    agree_win30_identical_input: count((r) => r.bpm_agree_win30),
    mean_js_ms: mean(ok.map((r) => r.js_ms)),
    mean_python_ms: mean(ok.map((r) => r.python_ms)),
  },
  key: {
    agree_fallback: count((r) => r.key_agree_fallback),
    agree_production: count((r) => r.key_agree_production),
  },
  rows,
};
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(report, null, 1));
console.log(`tracks=${report.n_tracks} scored=${report.n_scored} decode_failed=${report.n_decode_failed}`);
console.log(`bpm: agree_window=${report.bpm.agree_window}/${ok.length} agree_production=${report.bpm.agree_production}/${ok.length} agree_win30=${report.bpm.agree_win30_identical_input}/${ok.length} js_mean_ms=${report.bpm.mean_js_ms && report.bpm.mean_js_ms.toFixed(1)} py_mean_ms=${report.bpm.mean_python_ms && report.bpm.mean_python_ms.toFixed(1)}`);
console.log(`key: agree_fallback=${report.key.agree_fallback}/${ok.length} agree_production=${report.key.agree_production}/${ok.length}`);
for (const r of ok) {
  if (!r.bpm_agree_window || !r.key_agree_fallback) {
    console.log(`DISAGREE ${r.track_id} (${r.genre}): bpm js=${r.js_bpm} win=${r.python_window_bpm} prod=${r.python_production_bpm}; key js=${r.js_key} fb=${r.python_fallback_key} prod=${r.python_production_key}; segments=${r.n_segments}`);
  }
}
console.log(`report: ${OUT}`);
