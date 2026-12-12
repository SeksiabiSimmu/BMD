'use strict';
/**
 * Phase 18 WP4 (JS side): full-pipeline JS prototype vs Python production on
 * identical decoded audio (200 persistent tracks, exports from
 * scripts/phase18_real_parity.py in %TEMP%/bmd-phase18-parity/).
 * Writes evaluations/phase18/real-audio-parity.json + mismatch-catalog.json.
 * Measures implementation parity only — never accuracy vs humans (0 labels).
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');
const core = require('../tests/js/audio_core_portable');

const ROOT = path.join(__dirname, '..');
const EXPORT_DIR = path.join(os.tmpdir(), 'bmd-phase18-parity');
const OUT_DIR = path.join(ROOT, 'evaluations', 'phase18');

const doc = JSON.parse(fs.readFileSync(path.join(EXPORT_DIR, 'python_results.json'), 'utf8'));
const catalog = [];
const rows = [];

function classifyBpm(jsBpm, pyBpm) {
  if (jsBpm === null && pyBpm === null) return null;
  if (jsBpm === null || pyBpm === null) return 'Refusal-semantics mismatch';
  if (jsBpm === pyBpm) return null;
  const ratio = jsBpm / pyBpm;
  if (Math.abs(ratio - 2) <= 0.02 * 2 || Math.abs(ratio - 0.5) <= 0.02 * 0.5) {
    return 'Arbitration mismatch';
  }
  return 'Algorithm implementation mismatch';
}

function classifyKey(jsKey, pyKey) {
  if (jsKey === null && pyKey === null) return null;
  if (jsKey === null || pyKey === null) return 'Refusal-semantics mismatch';
  if (jsKey === pyKey) return null;
  const tonic = (k) => k.replace(/m$/, '');
  const mode = (k) => (k.endsWith('m') ? 'm' : '');
  if (tonic(jsKey) === tonic(pyKey) && mode(jsKey) !== mode(pyKey)) return 'Arbitration mismatch';
  return 'Algorithm implementation mismatch';
}

for (const r of doc.rows) {
  if (r.error) {
    rows.push({ track_id: r.track_id, genre: r.genre, error: r.error });
    catalog.push({ track_id: r.track_id, kind: 'decode', classification: 'Input/decode mismatch', detail: r.error });
    continue;
  }
  const safeName = path.basename(r.raw_file);
  const buf = fs.readFileSync(path.join(EXPORT_DIR, 'raw', safeName));
  const digest = crypto.createHash('sha256').update(buf).digest('hex');
  const all = new Float32Array(buf.length / 4);
  for (let i = 0; i < all.length; i++) all[i] = buf.readFloatLE(i * 4);
  const segments = r.segments.map((s) => [s.offset, all.slice(s.start, s.start + s.samples)]);
  const inputOk = digest === r.input_sha256;
  if (!inputOk) {
    catalog.push({ track_id: r.track_id, kind: 'input', classification: 'Input/decode mismatch', detail: `sha256 js=${digest} python=${r.input_sha256}` });
  }
  const tBpm = process.hrtime.bigint();
  const detail = core.bpmFromSegments(segments);
  const bpmMs = Number(process.hrtime.bigint() - tBpm) / 1e6;
  const jsBpm = detail.rescued ? null : detail.bpm;
  const tKey = process.hrtime.bigint();
  const jsKey = core.detectKeySegments(segments, 'A');
  const keyMs = Number(process.hrtime.bigint() - tKey) / 1e6;

  const bpmClass = classifyBpm(jsBpm, r.python_bpm);
  if (bpmClass) {
    catalog.push({
      track_id: r.track_id, genre: r.genre, kind: 'bpm', classification: bpmClass,
      js_bpm: jsBpm, python_bpm: r.python_bpm, js_e1: detail.e1_applied, python_e1: r.python_e1_applied,
      js_ambiguity: detail.ambiguity, python_ambiguity: r.python_ambiguity,
    });
  }
  const confDiff = Math.abs((detail.confidence || 0) - r.python_bpm_confidence);
  if (!bpmClass && confDiff > 0.02) {
    catalog.push({
      track_id: r.track_id, genre: r.genre, kind: 'confidence', classification: 'Confidence/gating mismatch',
      js_confidence: detail.confidence, python_confidence: r.python_bpm_confidence,
    });
  }
  const sectionsDiffer = JSON.stringify(detail.sections) !== JSON.stringify(r.python_sections);
  if (sectionsDiffer && !bpmClass) {
    catalog.push({
      track_id: r.track_id, genre: r.genre, kind: 'windowing', classification: 'Windowing mismatch',
      js_sections: detail.sections, python_sections: r.python_sections,
    });
  }
  const keyClass = classifyKey(jsKey, r.python_prod_key);
  if (keyClass) {
    catalog.push({
      track_id: r.track_id, genre: r.genre, kind: 'key', classification: keyClass,
      js_key: jsKey, python_key: r.python_prod_key, python_reason: r.python_prod_reason,
      python_fb_key: r.python_fb_key,
    });
  }
  rows.push({
    track_id: r.track_id, genre: r.genre, input_ok: inputOk,
    python_bpm: r.python_bpm, js_bpm: jsBpm, bpm_agree: jsBpm === r.python_bpm,
    python_confidence: r.python_bpm_confidence, js_confidence: detail.confidence,
    python_e1: r.python_e1_applied, js_e1: detail.e1_applied,
    python_prod_key: r.python_prod_key, js_key: jsKey, key_agree: jsKey === r.python_prod_key,
    python_decode_ms: r.python_decode_ms, python_bpm_ms: r.python_bpm_ms, python_key_ms: r.python_key_ms,
    js_bpm_ms: Math.round(bpmMs * 10) / 10, js_key_ms: Math.round(keyMs * 10) / 10,
  });
}

const ok = rows.filter((r) => !r.error);
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const byClass = {};
for (const c of catalog) byClass[c.classification] = (byClass[c.classification] || 0) + 1;
const report = {
  generated_by: 'scripts/phase18_real_parity.js (JS full pipeline) + scripts/phase18_real_parity.py (Python production)',
  note: 'Implementation parity on identical decoded audio. NOT accuracy vs humans (0 labels). '
        + 'JS key is Policy A (HPCP+EDMA); Python fallback recorded for refusal analysis.',
  n_tracks: doc.n_tracks,
  n_scored: ok.length,
  n_decode_failed: rows.length - ok.length,
  input_hash_mismatches: rows.filter((r) => r.input_ok === false).length,
  bpm: {
    agree_production: ok.filter((r) => r.bpm_agree).length,
    mean_js_ms: mean(ok.map((r) => r.js_bpm_ms)),
    mean_python_ms: mean(ok.map((r) => r.python_bpm_ms)),
    mean_python_decode_ms: mean(ok.map((r) => r.python_decode_ms)),
  },
  key: {
    agree_production: ok.filter((r) => r.key_agree).length,
    mean_js_ms: mean(ok.map((r) => r.js_key_ms)),
    mean_python_ms: mean(ok.map((r) => r.python_key_ms)),
  },
  mismatch_by_classification: byClass,
  rows,
};
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(path.join(OUT_DIR, 'real-audio-parity.json'), JSON.stringify(report, null, 1));
fs.writeFileSync(path.join(OUT_DIR, 'mismatch-catalog.json'), JSON.stringify({ generated_by: report.generated_by, mismatches: catalog, by_classification: byClass }, null, 1));
console.log(`tracks=${report.n_tracks} scored=${report.n_scored} decode_failed=${report.n_decode_failed} input_mismatch=${report.input_hash_mismatches}`);
console.log(`bpm agree=${report.bpm.agree_production}/${ok.length} js_ms=${report.bpm.mean_js_ms && report.bpm.mean_js_ms.toFixed(1)} py_bpm_ms=${report.bpm.mean_python_ms && report.bpm.mean_python_ms.toFixed(1)} py_decode_ms=${report.bpm.mean_python_decode_ms && report.bpm.mean_python_decode_ms.toFixed(1)}`);
console.log(`key agree=${report.key.agree_production}/${ok.length} js_ms=${report.key.mean_js_ms && report.key.mean_js_ms.toFixed(1)} py_ms=${report.key.mean_python_ms && report.key.mean_python_ms.toFixed(1)}`);
console.log(`mismatches by class: ${JSON.stringify(byClass)}`);
