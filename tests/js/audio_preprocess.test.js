'use strict';
// Phase 20 WP2: deterministic preprocessing candidate unit pins.
const { test } = require('node:test');
const assert = require('node:assert');
const pre = require('./audio_preprocess');
require('./ffmpeg_resample_kernel'); // sets globalThis.SWR_KERNELS_48K_8K

const rms = (xs) => Math.sqrt(xs.reduce((a, b) => a + b * b, 0) / xs.length);

test('downmix modes: mean, sum, left, mono passthrough', () => {
  const L = new Float32Array([1, -1, 0.5]);
  const R = new Float32Array([0.5, -0.5, 0.5]);
  assert.deepStrictEqual([...pre.downmix([L, R], 'mean')], [0.75, -0.75, 0.5]);
  assert.deepStrictEqual([...pre.downmix([L, R], 'sum')], [1.5, -1.5, 1.0]);
  assert.deepStrictEqual([...pre.downmix([L, R], 'left')], [1, -1, 0.5]);
  assert.deepStrictEqual([...pre.downmix([L], 'mean')], [1, -1, 0.5]);
  assert.throws(() => pre.downmix([L, new Float32Array(2)], 'mean'), /lengths differ/);
  assert.throws(() => pre.downmix([L, R], 'bogus'), /unknown mode/);
});

test('sinc resampler preserves DC exactly and counts samples', () => {
  const dc = new Float32Array(4800).fill(0.25);
  const out = pre.resampleWindowedSinc(dc, 48000, 8000);
  assert.strictEqual(out.length, 800);
  for (const v of out) assert.ok(Math.abs(v - 0.25) < 1e-6, `dc drift ${v}`);
});

test('sinc resampler preserves a low sine (amplitude + count)', () => {
  const sr = 48000;
  const input = new Float32Array(sr);
  for (let i = 0; i < sr; i++) input[i] = 0.5 * Math.sin((2 * Math.PI * 440 * i) / sr);
  const out = pre.resampleWindowedSinc(input, sr, 8000);
  assert.strictEqual(out.length, 8000);
  const amp = rms(out) * Math.SQRT2;
  assert.ok(Math.abs(amp - 0.5) < 0.01, `amp ${amp}`);
});

test('linear resampler counts samples and preserves DC', () => {
  const dc = new Float32Array(4800).fill(-0.1);
  const out = pre.resampleLinear(dc, 48000, 8000);
  assert.strictEqual(out.length, 800);
  assert.ok(Math.abs(out[400] + 0.1) < 1e-7);
});

test('preprocess end-to-end: stereo 48k -> mono 8k deterministic', () => {
  const sr = 48000;
  const L = new Float32Array(sr);
  const R = new Float32Array(sr);
  for (let i = 0; i < sr; i++) {
    L[i] = 0.4 * Math.sin((2 * Math.PI * 220 * i) / sr);
    R[i] = 0.4 * Math.sin((2 * Math.PI * 220 * i) / sr);
  }
  const a = pre.preprocess([L, R], sr, {});
  const b = pre.preprocess([L, R], sr, {});
  assert.strictEqual(a.length, 8000);
  assert.deepStrictEqual([...a], [...b]); // deterministic
  const amp = rms(a) * Math.SQRT2;
  assert.ok(Math.abs(amp - 0.4) < 0.01, `mean-downmix amp ${amp}`);
});

test('swr-matched resampler: DC preserved, impulse peak lands at centre', () => {
  const dc = new Float32Array(48000).fill(0.3);
  const outDc = pre.resampleSwrMatched(dc, 48000, 8000);
  assert.strictEqual(outDc.length, 8000);
  for (let i = 100; i < 7900; i += 500) assert.ok(Math.abs(outDc[i] - 0.3) < 1e-3, `dc ${outDc[i]}`);
  const imp = new Float32Array(144000);
  imp[48000] = 1.0;
  const outImp = pre.resampleSwrMatched(imp, 48000, 8000);
  let peakIdx = 0;
  for (let i = 0; i < outImp.length; i++) if (Math.abs(outImp[i]) > Math.abs(outImp[peakIdx])) peakIdx = i;
  assert.strictEqual(peakIdx, 8000);
  assert.ok(Math.abs(outImp[8000] - 0.1617) < 0.01, `peak ${outImp[8000]}`);
  assert.throws(() => pre.resampleSwrMatched(dc, 44100, 8000), /48000->8000/);
});

test('kaiser window sums positive and peaks at centre', () => {
  const w = pre.kaiserWindow(8.6, 64);
  assert.ok(w[32] > w[0]);
  assert.ok(w.every((v) => v >= 0));
  assert.ok(w[32] > 0.99 && w[31] > 0.99); // centre pair of an even-length window
});
