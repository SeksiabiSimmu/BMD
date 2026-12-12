'use strict';
/**
 * Deterministic browser preprocessing (Phase 20 WP2 Candidate B) — EXPERIMENTAL.
 *
 * Explicit contract (see evaluations/phase19/preprocessing-contract.md):
 *   downmix: 'mean' (sum/nChannels, default) | 'sum' | 'left' (channel 0)
 *   resample: windowed-sinc (Kaiser beta 8.6, cutoff 0.97 * min(1, out/in),
 *             half-width 32 input samples, kernel normalized per output,
 *             zero-padding at edges, outLen = round(n * outRate/inRate))
 *             or 'linear' (for comparison experiments only)
 *   No clipping, no normalization, no hidden gain. Non-finite input samples
 *   are preserved as-is here (detectors refuse them downstream, Phase 12/18
 *   guards); this layer never invents or repairs samples.
 * Deterministic: pure function of (channels, inRate, outRate, options).
 */
function downmix(channels, mode = 'mean') {
  if (!channels || !channels.length) return new Float32Array(0);
  const n = channels[0].length;
  for (const ch of channels) {
    if (!ch || ch.length !== n) throw new Error('downmix: channel lengths differ');
  }
  if (mode === 'left' || channels.length === 1) {
    return channels[0] instanceof Float32Array ? channels[0] : Float32Array.from(channels[0]);
  }
  const out = new Float32Array(n);
  if (mode === 'mean') {
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (const ch of channels) s += ch[i];
      out[i] = s / channels.length;
    }
    return out;
  }
  if (mode === 'sum') {
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (const ch of channels) s += ch[i];
      out[i] = s;
    }
    return out;
  }
  throw new Error(`downmix: unknown mode ${mode}`);
}

function resampleLinear(input, inRate, outRate) {
  const ratio = outRate / inRate;
  const outLen = Math.round(input.length * ratio);
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i++) {
    const pos = i / ratio;
    const lo = Math.floor(pos);
    const frac = pos - lo;
    const a = input[Math.min(lo, input.length - 1)];
    const b = input[Math.min(lo + 1, input.length - 1)];
    out[i] = a + (b - a) * frac;
  }
  return out;
}

function i0Bessel(x) {
  // I0 via series expansion (deterministic, no Bessel dependency).
  let sum = 1.0;
  let term = 1.0;
  const quarter = (x * x) / 4;
  for (let k = 1; k <= 24; k++) {
    term *= quarter / (k * k);
    sum += term;
  }
  return sum;
}

function kaiserAt(beta, r, denom) {
  if (Math.abs(r) >= 1) return 0;
  return i0Bessel(beta * Math.sqrt(Math.max(0, 1 - r * r))) / denom;
}

function kaiserWindow(beta, n) {
  const i0 = i0Bessel;
  const denom = i0(beta);
  const w = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const r = (2 * i) / (n - 1) - 1;
    w[i] = i0(beta * Math.sqrt(Math.max(0, 1 - r * r))) / denom;
  }
  return w;
}

function resampleWindowedSinc(input, inRate, outRate, opts = {}) {
  const ratio = outRate / inRate;
  const outLen = Math.round(input.length * ratio);
  const out = new Float32Array(outLen);
  if (outLen === 0 || input.length === 0) return out;
  if (inRate === outRate) return Float32Array.from(input);
  const beta = opts.beta !== undefined ? opts.beta : 8.6;
  const cutoffRatio = opts.cutoff !== undefined ? opts.cutoff : 0.97;
  const halfWidth = opts.halfWidth !== undefined ? opts.halfWidth : 32;
  const fc = Math.min(1.0, ratio) * cutoffRatio; // in input-rate-normalized freq (cycles/sample /2)
  const taps = 2 * halfWidth;
  const denom = i0Bessel(beta);
  const scale = Math.min(1.0, ratio);
  // Cache per fractional-phase kernel: weights depend only on frac(center),
  // which repeats every denominator step (e.g. 6 for 48k->8k). Identical math,
  // avoids recomputing the Kaiser I0 series per tap per output.
  const kernelCache = new Map();
  function kernelFor(fracKey, center) {
    let kern = kernelCache.get(fracKey);
    if (kern) return kern;
    kern = new Float64Array(taps);
    const start = Math.ceil(center - halfWidth);
    for (let k = 0; k < taps; k++) {
      const d = center - (start + k);
      const sinc = d === 0 ? 1.0 : Math.sin(Math.PI * fc * d) / (Math.PI * d);
      kern[k] = sinc * kaiserAt(beta, d / halfWidth, denom) * scale;
    }
    kernelCache.set(fracKey, kern);
    return kern;
  }
  for (let i = 0; i < outLen; i++) {
    const center = i / ratio;
    const start = Math.ceil(center - halfWidth);
    const kern = kernelFor(Math.round((center - Math.floor(center)) * 1e6), center);
    let acc = 0;
    let wsum = 0;
    for (let k = 0; k < taps; k++) {
      const idx = start + k;
      if (idx < 0 || idx >= input.length) continue;
      const w = kern[k];
      acc += input[idx] * w;
      wsum += w;
    }
    // Dividing by wsum renormalizes at edges (documented edge behaviour:
    // constant signals are preserved exactly, including at boundaries).
    out[i] = wsum ? acc / wsum : 0;
  }
  return out;
}

/**
 * libswresample-matched polyphase resampler for 48000 -> 8000 Hz.
 * Kernels are MEASURED ffmpeg impulse responses (scripts/phase20_measure_swr.py,
 * tests/js/ffmpeg_resample_kernel.js) — system identification of the production
 * resampler's filter, not detector tuning. Taps with |k| <= 1e-4 are dropped
 * (measured support ~25/phase of 96) for speed; DC gain remains 1.
 * Throws unless kernels are loaded and the rate pair is exactly 48000->8000.
 */
function resampleSwrMatched(input, inRate, outRate) {
  if (inRate !== 48000 || outRate !== 8000) {
    throw new Error(`swr-match supports only 48000->8000, got ${inRate}->${outRate}`);
  }
  const kernels = (typeof globalThis !== 'undefined' && globalThis.SWR_KERNELS_48K_8K) || null;
  if (!kernels) throw new Error('swr-match kernels not loaded (ffmpeg_resample_kernel.js)');
  const outLen = Math.floor(input.length / 6);
  const out = new Float32Array(outLen);
  for (let p = 0; p < 6; p++) {
    const kern = kernels[String(p)];
    for (let ti = 0; ti < kern.length; ti++) {
      const kval = kern[ti];
      if (Math.abs(kval) <= 1e-4) continue;
      const t = ti - 48;
      // out[i] += K[p][t] * input[(i-t)*6 + p]
      const i0 = Math.max(0, t);
      const i1 = Math.min(outLen, Math.floor((input.length - 1 - p) / 6) + t + 1);
      for (let i = i0; i < i1; i++) {
        out[i] += kval * input[(i - t) * 6 + p];
      }
    }
  }
  return out;
}

/**
 * Full deterministic preprocessing: multichannel @inRate -> mono @outRate.
 * options: {downmix:'mean'|'sum'|'left', resampler:'sinc'|'linear'|'swrmatch', outRate}
 */
function preprocess(channels, inRate, opts = {}) {
  const outRate = opts.outRate || 8000;
  const mono = downmix(channels, opts.downmix || 'mean');
  if (inRate === outRate) return mono;
  const kind = opts.resampler || 'sinc';
  if (kind === 'linear') return resampleLinear(mono, inRate, outRate);
  if (kind === 'swrmatch') return resampleSwrMatched(mono, inRate, outRate);
  return resampleWindowedSinc(mono, inRate, outRate, opts);
}

const AudioPreprocess = { downmix, resampleLinear, resampleWindowedSinc, resampleSwrMatched, preprocess, kaiserWindow };
if (typeof module !== 'undefined' && module.exports) {
  module.exports = AudioPreprocess;
}
if (typeof globalThis !== 'undefined') {
  globalThis.AudioPreprocess = AudioPreprocess;
}
