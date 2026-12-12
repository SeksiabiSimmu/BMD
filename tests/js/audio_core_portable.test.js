'use strict';
// Phase 14 WP4/WP5: portable JS Audio Core prototype — unit pins + golden parity.
// Parity floors below are the MEASURED Phase 14 results (scripts/audio_core_parity.js):
// BPM single-window JS agreed with the full Python pipeline on 21/21 golden cases and
// Goertzel/KK key agreed with Python fallback (and production) on 31/31. These are
// exact-count assertions on purpose: any future disagreement fails loudly here and
// must be investigated, never absorbed by widening tolerances.
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const core = require('./audio_core_portable');

const GOLDEN_DIR = path.join(__dirname, '..', 'fixtures', 'golden');

test('pyRound matches Python bankers rounding', () => {
  assert.strictEqual(core.pyRound(2.5), 2);
  assert.strictEqual(core.pyRound(3.5), 4);
  assert.strictEqual(core.pyRound(2.4), 2);
  assert.strictEqual(core.pyRound(2.6), 3);
  assert.strictEqual(core.pyRound(-2.5), -2);
});

test('camelotKey matches the canonical wheel spot checks', () => {
  assert.strictEqual(core.camelotKey('C'), '8B');
  assert.strictEqual(core.camelotKey('Am'), '8A');
  assert.strictEqual(core.camelotKey('F#m'), '11A');
  assert.strictEqual(core.camelotKey('Eb'), null); // detector never emits flats
  assert.strictEqual(core.camelotKey(null), null);
});

test('readWav16 rejects non-PCM16 mono fixtures', () => {
  assert.throws(() => core.readWav16(Buffer.from('not a wav buffer at all.....')), /RIFF/);
});

test('detectors refuse non-finite samples like Python', () => {
  const bad = new Float32Array(8000 * 5).fill(0.1);
  bad[100] = Infinity;
  assert.strictEqual(core.detectBpm(bad), null);
  assert.strictEqual(core.detectKey(bad), null);
  const nan = new Float32Array(8000 * 5).fill(NaN);
  assert.strictEqual(core.detectBpm(nan), null);
  assert.strictEqual(core.detectKey(nan), null);
});

test('golden parity: JS BPM agrees with Python pipeline on every case', () => {
  const golden = JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, 'golden.json'), 'utf8'));
  const bpmCases = golden.cases.filter((c) => c.kind === 'bpm');
  assert.ok(bpmCases.length >= 20);
  for (const c of bpmCases) {
    const { samples } = core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, path.basename(c.file))));
    const reading = core.detectWindow(samples);
    const js = reading && !reading.gated ? Math.round(reading.bpm) : null;
    assert.strictEqual(js, c.python_got, `${c.id}: js=${js} python=${c.python_got}`);
  }
});

test('phase18 full pipeline: JS BPM (aggregation+E1) matches Python golden', () => {
  const golden = JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, 'golden.json'), 'utf8'));
  for (const c of golden.cases.filter((x) => x.kind === 'bpm')) {
    const { samples } = core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, path.basename(c.file))));
    assert.strictEqual(core.detectBpmFull(samples), c.python_got, c.id);
  }
});

test('phase18 aggregation: section disagreement + contested recorded from Python', () => {
  const load = (name) => core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, name))).samples;
  // Expectations recorded from production Python (see BMD_PHASE14/18 reports):
  // 120+60 segments -> bpm 120, alt 60, contested, section-disagreement, no E1.
  const d = core.bpmFromSegments([[0.0, load('bpm-four_floor-120.wav')], [30.0, load('bpm-four_floor-60.wav')]]);
  assert.strictEqual(d.bpm, 120);
  assert.strictEqual(d.alt_bpm, 60);
  assert.strictEqual(d.contested, true);
  assert.strictEqual(d.ambiguity, 'section-disagreement');
  assert.deepStrictEqual(d.sections, [120, 60]);
  assert.strictEqual(d.e1_applied, false);
});

test('phase18 HPCP Policy A matches Python production key on golden', () => {
  const golden = JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, 'golden.json'), 'utf8'));
  for (const c of golden.cases.filter((x) => x.kind === 'key')) {
    const { samples } = core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, path.basename(c.file))));
    assert.strictEqual(core.detectKeySegments([[0.0, samples]], 'A'), c.python_production_key, c.id);
  }
});

test('phase18 policies B/C stay experimental and separate from A', () => {
  const { samples } = core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, 'key-major-C.wav')));
  const a = core.detectKeySegments([[0.0, samples]], 'A');
  assert.strictEqual(a, 'C');
  assert.strictEqual(core.detectKeySegments([[0.0, samples]], 'B'), 'C');
  assert.ok(core.POLICY_C.tonic_margin >= 0.10);
});

test('golden parity: JS key agrees with Python fallback on every case', () => {
  const golden = JSON.parse(fs.readFileSync(path.join(GOLDEN_DIR, 'golden.json'), 'utf8'));
  const keyCases = golden.cases.filter((c) => c.kind === 'key');
  assert.ok(keyCases.length >= 30);
  for (const c of keyCases) {
    const { samples } = core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, path.basename(c.file))));
    assert.strictEqual(core.detectKey(samples), c.python_fallback_key, c.id);
  }
});
