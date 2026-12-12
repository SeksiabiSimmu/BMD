'use strict';
/**
 * Portable JavaScript Audio Core subset (Phase 14 WP4) — EXPERIMENTAL.
 *
 * Faithful ports of the production Python algorithms in app/helper/audio_core.py:
 *   _rms_envelope, _goertzel_mag, _tempo_prior, _offbeat_ratio,
 *   _swing_deviation, _accent_modulation, _detect_window (single window),
 *   _octave_powers, _chroma, _key_from_blocks/_score_key (Goertzel+KK path),
 *   camelot_key.
 * Deliberately NOT ported (documented divergences):
 *   - multi-window aggregation (_aggregate_windows) and E1 swap: JS reads one
 *     window; Python golden outputs come from the full pipeline.
 *   - HPCP+EDMA key detection (production primary): JS implements the
 *     Goertzel+KK fallback — parity for key is measured against
 *     python_fallback_key, and python_production_key is reported alongside.
 * No dependencies; standard JS only. Deterministic; no I/O except readWav16
 * taking a Buffer the caller owns. Detectors refuse non-finite samples
 * (return null/None-equivalent) exactly like the Python guards.
 */

// Mirrors Python's round(): banker's rounding (half-to-even). Used wherever the
// Python code rounds (window centres, block picks, final BPM int).
function pyRound(x) {
  const f = Math.floor(x);
  const diff = x - f;
  if (diff < 0.5) return f;
  if (diff > 0.5) return f + 1;
  return f % 2 === 0 ? f : f + 1;
}

const DECODE_RATE = 8000;
const BPM_MIN = 50;
const BPM_MAX = 300;
const BPM_MIN_STRENGTH = 5.0;
const BPM_SUBHARMONIC_RATIO = 0.8;
const BPM_OCTAVE_HARM_MIN = 0.55;
const BPM_OFFBEAT_RATIO_MAX = 0.42;
const BPM_ALT_RATIO = 0.55;
const BPM_SWING_HARM_MIN = 0.55;
const BPM_SWING_TRIPLET_HARM_MIN = 0.8;
const BPM_SWING_SEC_MIN = 0.15;
const KEY_WINDOW_SEC = 4;
const MAX_KEY_WINDOWS = 8;
const KEY_TONIC_MARGIN = 0.05;
const KEY_MODE_MARGIN = 0.015;
const KEY_MIN_FIT = 0.45;
const PITCHES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const OCTAVE_WEIGHTS = [3.0, 2.0, 1.4, 1.0];
const KK_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
const KK_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];
const CAMELOT_MAJOR = {0: '8B', 7: '9B', 2: '10B', 9: '11B', 4: '12B', 11: '1B', 6: '2B', 1: '3B', 8: '4B', 3: '5B', 10: '6B', 5: '7B'};
const CAMELOT_MINOR = {9: '8A', 4: '9A', 11: '10A', 6: '11A', 1: '12A', 8: '1A', 3: '2A', 10: '3A', 5: '4A', 0: '5A', 7: '6A', 2: '7A'};

// Python `for i in range(len(_HANN))`: 0.5 - 0.5*cos(2*pi*i/(32000-1)).
const HANN = new Float64Array(DECODE_RATE * KEY_WINDOW_SEC);
for (let i = 0; i < HANN.length; i++) {
  HANN[i] = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (DECODE_RATE * KEY_WINDOW_SEC - 1));
}

function camelotKey(key) {
  if (!key || typeof key !== 'string') return null;
  const text = key.trim();
  const minor = text.endsWith('m');
  const tonic = minor ? text.slice(0, -1) : text;
  const pc = PITCHES.indexOf(tonic);
  if (pc < 0) return null;
  return (minor ? CAMELOT_MINOR : CAMELOT_MAJOR)[pc];
}

function readWav16(buffer) {
  // Minimal RIFF reader for the golden fixtures: PCM, mono, 16-bit. Anything
  // else is a hard error (documented failure contract) — no silent resampling.
  if (buffer.length < 44 || buffer.toString('ascii', 0, 4) !== 'RIFF') {
    throw new Error('not a RIFF/WAVE buffer');
  }
  let fmt = null;
  let dataOff = -1;
  let dataLen = 0;
  for (let off = 12; off + 8 <= buffer.length;) {
    const id = buffer.toString('ascii', off, off + 4);
    const size = buffer.readUInt32LE(off + 4);
    if (id === 'fmt ') {
      fmt = {
        format: buffer.readUInt16LE(off + 8),
        channels: buffer.readUInt16LE(off + 10),
        rate: buffer.readUInt32LE(off + 12),
        bits: buffer.readUInt16LE(off + 22),
      };
    } else if (id === 'data') {
      dataOff = off + 8;
      dataLen = size;
    }
    off += 8 + size + (size % 2);
  }
  if (!fmt || dataOff < 0) throw new Error('WAV missing fmt/data chunk');
  if (fmt.format !== 1 || fmt.channels !== 1 || fmt.bits !== 16) {
    throw new Error(`unsupported WAV: format=${fmt.format} channels=${fmt.channels} bits=${fmt.bits}`);
  }
  const n = Math.floor(dataLen / 2);
  const samples = new Float32Array(n);
  for (let i = 0; i < n; i++) samples[i] = buffer.readInt16LE(dataOff + 2 * i) / 32768;
  return { samples, sampleRate: fmt.rate };
}

function rmsEnvelope(samples, frame = 256, hop = 128) {
  const n = samples.length;
  if (n < frame * 2) return [];
  const prefix = new Float64Array(n + 1);
  let acc = 0;
  for (let i = 0; i < n; i++) {
    acc += samples[i] * samples[i];
    prefix[i + 1] = acc;
  }
  const out = [];
  for (let i = 0; i + frame <= n; i += hop) {
    out.push(Math.sqrt(Math.max(0, prefix[i + frame] - prefix[i]) / frame));
  }
  return out;
}

function goertzelMag(data, frequencyHz, rate) {
  const coefficient = 2 * Math.cos((2 * Math.PI * frequencyHz) / rate);
  let s1 = 0;
  let s2 = 0;
  for (let i = 0; i < data.length; i++) {
    const s0 = data[i] + coefficient * s1 - s2;
    s2 = s1;
    s1 = s0;
  }
  return Math.sqrt(Math.max(0, s1 * s1 + s2 * s2 - coefficient * s1 * s2));
}

function tempoPrior(bpm) {
  return Math.exp(-0.5 * Math.pow(Math.log2(bpm / 110.0) / 0.8, 2));
}

function offbeatRatio(env, slowBpm, frameRate) {
  const period = (60 * frameRate) / slowBpm;
  const win = Math.max(1, Math.trunc(0.18 * period));
  const n = env.length;
  let onSum = 0, onCount = 0, offSum = 0, offCount = 0;
  for (let k = 0; ; k++) {
    const centres = [[pyRound(k * period), true], [pyRound((k + 0.5) * period), false]];
    for (const [centre, isBeat] of centres) {
      for (let i = centre - win; i <= centre + win; i++) {
        if (i >= 0 && i < n) {
          if (isBeat) { onSum += env[i]; onCount++; } else { offSum += env[i]; offCount++; }
        }
      }
    }
    if (k * period - win >= n && (k + 0.5) * period - win >= n) break;
  }
  const onMean = onCount ? onSum / onCount : 0;
  return onMean > 0 && offCount ? offSum / offCount / onMean : 1.0;
}

function swingDeviation(env, bpm, frameRate) {
  const period = (60 * frameRate) / bpm;
  const bins = new Array(16).fill(0);
  const counts = new Array(16).fill(0);
  for (let i = 0; i < env.length; i++) {
    const slot = Math.trunc(((i / period) % 1.0) * 16);
    bins[slot] += env[i];
    counts[slot] += 1;
  }
  const profile = bins.map((b, i) => (counts[i] ? b / counts[i] : 0.0));
  let beat = 0;
  for (let i = 1; i < 16; i++) if (profile[i] > profile[beat]) beat = i;
  if (profile[beat] <= 0) return [0, 0.0];
  let offset = 4;
  for (let k = 5; k <= 12; k++) {
    if (profile[(beat + k) % 16] > profile[(beat + offset) % 16]) offset = k;
  }
  return [Math.abs(offset - 8), profile[(beat + offset) % 16] / profile[beat]];
}

function accentModulation(env, bpm, frameRate) {
  const period = (60 * frameRate) / bpm;
  const win = Math.max(1, Math.trunc(0.18 * period));
  const amps = [];
  const n = env.length;
  for (let k = 0; pyRound(k * period) + win < n; k++) {
    const centre = pyRound(k * period);
    let m = -Infinity;
    for (let i = Math.max(0, centre - win); i <= centre + win && i < n; i++) {
      if (env[i] > m) m = env[i];
    }
    amps.push(m);
  }
  if (amps.length < 16) return [0.0, 0.0, 1.0, 1.0];
  const meanAmp = amps.reduce((a, b) => a + b, 0) / amps.length || 1.0;
  const modulation = (freq) => {
    let re = 0, im = 0;
    for (let i = 0; i < amps.length; i++) {
      re += amps[i] * Math.cos(2 * Math.PI * freq * i);
      im -= amps[i] * Math.sin(2 * Math.PI * freq * i);
    }
    return Math.hypot(re, im) / (amps.length * meanAmp);
  };
  const accent = (cycles) => {
    let best = 1.0;
    for (let rotation = 0; rotation < cycles; rotation++) {
      let cSum = 0, cN = 0, rSum = 0, rN = 0;
      for (let i = 0; i < amps.length; i++) {
        if (i % cycles === rotation) { cSum += amps[i]; cN++; } else { rSum += amps[i]; rN++; }
      }
      if (cN && rN && rSum > 0) best = Math.max(best, (cSum / cN) / (rSum / rN));
    }
    return best;
  };
  return [modulation(0.25), modulation(0.5), accent(4), accent(2)];
}

function allFinite(samples) {
  for (let i = 0; i < samples.length; i++) {
    if (!Number.isFinite(samples[i])) return false;
  }
  return true;
}

// Single-window tempogram reading, mirroring _detect_window's arbitration chain.
function detectWindow(samples, minBpm = BPM_MIN, maxBpm = BPM_MAX) {
  if (!allFinite(samples)) return null;
  const rms = rmsEnvelope(samples);
  if (rms.length < 17) return null;
  const env = [];
  for (let i = 1; i < rms.length; i++) env.push(Math.max(0, rms[i] - rms[i - 1]));
  const meanRms = rms.reduce((a, b) => a + b, 0) / rms.length;
  if (Math.max(...env) < 0.05 * (meanRms || 1.0)) return null;
  const mean = env.reduce((a, b) => a + b, 0) / env.length;
  const centred = env.map((e) => e - mean);
  const frameRate = DECODE_RATE / 128.0;
  const step = 0.5;
  const gridCount = Math.trunc((maxBpm - minBpm) / step) + 1;
  const grid = Array.from({ length: gridCount }, (_, i) => minBpm + step * i);
  const nearestIdx = (target) => {
    let best = 0;
    for (let i = 1; i < grid.length; i++) {
      if (Math.abs(grid[i] - target) < Math.abs(grid[best] - target)) best = i;
    }
    return best;
  };
  const magnitudes = grid.map((bpm) => goertzelMag(centred, bpm / 60.0, frameRate));
  const scores = grid.map((bpm) =>
    magnitudes[grid.indexOf(bpm)] +
    0.5 * goertzelMag(centred, (2 * bpm) / 60.0, frameRate) +
    0.33 * goertzelMag(centred, (3 * bpm) / 60.0, frameRate));
  let peakIdx = 0;
  for (let i = 1; i < scores.length; i++) if (scores[i] > scores[peakIdx]) peakIdx = i;
  let peak = grid[peakIdx];
  const meanMag = magnitudes.reduce((a, b) => a + b, 0) / magnitudes.length;
  const meanScore = scores.reduce((a, b) => a + b, 0) / scores.length;
  const gated = magnitudes[peakIdx] < BPM_MIN_STRENGTH * meanMag &&
    scores[peakIdx] < BPM_MIN_STRENGTH * meanScore;
  const evidence = meanScore ? scores[peakIdx] / meanScore : 0.0;
  let swung = false;
  for (const [divisor, harmMin] of [[2, BPM_SWING_HARM_MIN], [3, BPM_SWING_TRIPLET_HARM_MIN]]) {
    const candIdx = nearestIdx(peak / divisor);
    const candidate = grid[candIdx];
    if (candidate < minBpm || candidate === peak || scores[candIdx] < harmMin * scores[peakIdx]) continue;
    const [deviation, secStrength] = swingDeviation(env, candidate, frameRate);
    if (deviation === 0 || secStrength < BPM_SWING_SEC_MIN) continue;
    if (deviation < 2 && tempoPrior(candidate) <= tempoPrior(peak)) continue;
    peak = candidate; peakIdx = candIdx; swung = true;
    break;
  }
  if (!swung) {
    const halfIdx = nearestIdx(peak / 2);
    const half = grid[halfIdx];
    if (half >= minBpm && scores[halfIdx] >= BPM_OCTAVE_HARM_MIN * scores[peakIdx] &&
        tempoPrior(half) > tempoPrior(peak) &&
        offbeatRatio(env, half, frameRate) <= BPM_OFFBEAT_RATIO_MAX) {
      peak = half; peakIdx = halfIdx;
    }
  }
  {
    const halfIdx = nearestIdx(peak / 2);
    const half = grid[halfIdx];
    if (half >= minBpm && tempoPrior(half) > tempoPrior(peak)) {
      const [mod4, mod2, accent4, accent2] = accentModulation(env, peak, frameRate);
      if ((mod4 >= 0.10 && mod4 >= 2.5 * mod2) || (accent4 >= 1.6 && accent4 >= 1.3 * accent2)) {
        peak = half; peakIdx = halfIdx;
      }
    }
  }
  for (let iter = 0; iter < 2; iter++) {
    const halfIdx = nearestIdx(peak / 2);
    const half = grid[halfIdx];
    if (half < minBpm || scores[halfIdx] < BPM_SUBHARMONIC_RATIO * scores[peakIdx] ||
        tempoPrior(half) < 0.35 * tempoPrior(peak)) break;
    peak = half; peakIdx = halfIdx;
  }
  let bpm = peak;
  if (peakIdx > 0 && peakIdx < grid.length - 1) {
    const left = scores[peakIdx - 1], mid = scores[peakIdx], right = scores[peakIdx + 1];
    const denominator = left - 2 * mid + right;
    if (denominator < 0) {
      bpm = peak + step * Math.max(-1.0, Math.min(1.0, (0.5 * (left - right)) / denominator));
    }
  }
  bpm = Math.max(minBpm, Math.min(maxBpm, bpm));
  let altBpm = null, altRatio = 0.0;
  for (const rivalIdx of [nearestIdx(peak / 2), nearestIdx(peak * 2)]) {
    const rival = grid[rivalIdx];
    if (rival !== peak && scores[peakIdx] > 0) {
      const ratio = scores[rivalIdx] / scores[peakIdx];
      if (ratio > altRatio) { altBpm = rival; altRatio = ratio; }
    }
  }
  const rivalRatio = altRatio;
  if (altRatio < BPM_ALT_RATIO) { altBpm = null; altRatio = 0.0; }
  const confidence = scores[peakIdx] > 0
    ? Math.max(0.0, Math.min(0.99, 1.0 - meanScore / scores[peakIdx])) : 0.0;
  return {
    bpm, confidence, gated, evidence,
    strength: meanScore ? scores[peakIdx] / meanScore : 0.0,
    altBpm, altRatio, rivalRatio,
    contested: altRatio >= 0.70, swung,
  };
}

// Single-window BPM answer mirroring detect_bpm on one stretch: gated or
// unreadable windows refuse (null). Aggregation/E1 are Python-side only.
function detectBpm(samples) {
  const reading = detectWindow(samples);
  if (!reading || reading.gated) return null;
  return pyRound(reading.bpm);
}

function octavePowers(block) {
  let offset = 0;
  for (let i = 0; i < block.length; i++) offset += block[i];
  offset /= block.length;
  const dataLen = Math.min(block.length, HANN.length);
  const row0 = new Float64Array(dataLen);
  for (let i = 0; i < dataLen; i++) row0[i] = (block[i] - offset) * HANN[i];
  const powers = [];
  for (let k = 0; k < 12; k++) {
    const row = [];
    for (const octave of [-2, -1, 0, 1]) {
      const frequency = 440.0 * Math.pow(2, (k - 9) / 12 + octave);
      const coefficient = 2 * Math.cos((2 * Math.PI * frequency) / DECODE_RATE);
      let s1 = 0, s2 = 0;
      for (let i = 0; i < dataLen; i++) {
        const s0 = row0[i] + coefficient * s1 - s2;
        s2 = s1; s1 = s0;
      }
      row.push(Math.max(0.0, s1 * s1 + s2 * s2 - coefficient * s1 * s2));
    }
    powers.push(row);
  }
  return powers;
}

function correlate(a, b) {
  const meanA = a.reduce((x, y) => x + y, 0) / a.length;
  const meanB = b.reduce((x, y) => x + y, 0) / b.length;
  let num = 0, denA = 0, denB = 0;
  for (let i = 0; i < a.length; i++) {
    num += (a[i] - meanA) * (b[i] - meanB);
    denA += (a[i] - meanA) ** 2;
    denB += (b[i] - meanB) ** 2;
  }
  denA = Math.sqrt(denA); denB = Math.sqrt(denB);
  return denA && denB ? num / (denA * denB) : 0.0;
}

function scoreKey(chromas, weights) {
  const weightTotal = weights.reduce((a, b) => a + b, 0);
  const scores = new Map();
  for (let tonic = 0; tonic < 12; tonic++) {
    for (const [mode, profile] of [['', KK_MAJOR], ['m', KK_MINOR]]) {
      let total = 0;
      for (let w = 0; w < chromas.length; w++) {
        const chroma = chromas[w];
        const rotated = chroma.slice(tonic).concat(chroma.slice(0, tonic));
        total += weights[w] * correlate(rotated, profile);
      }
      scores.set(`${tonic}${mode}`, total / weightTotal);
    }
  }
  let tonic = 0, second = -1;
  for (let t = 1; t < 12; t++) {
    const s = Math.max(scores.get(`${t}`), scores.get(`${t}m`));
    const sBest = Math.max(scores.get(`${tonic}`), scores.get(`${tonic}m`));
    const sSecond = second < 0 ? -Infinity : Math.max(scores.get(`${second}`), scores.get(`${second}m`));
    if (s > sBest) { second = tonic; tonic = t; }
    else if (s > sSecond) second = t;
  }
  const tonicScore = (t) => Math.max(scores.get(`${t}`), scores.get(`${t}m`));
  if (tonicScore(tonic) - tonicScore(second) < KEY_TONIC_MARGIN) return null;
  const majorScore = scores.get(`${tonic}`);
  const minorScore = scores.get(`${tonic}m`);
  if (Math.abs(majorScore - minorScore) < KEY_MODE_MARGIN) return null;
  const mode = majorScore > minorScore ? '' : 'm';
  if (scores.get(`${tonic}${mode}`) < KEY_MIN_FIT) return null;
  return PITCHES[tonic] + mode;
}

function keyFromBlocks(blocks) {
  if (!blocks.length) return null;
  const chromas = blocks.map((block) => {
    const powers = octavePowers(block);
    const values = powers.map((row) =>
      Math.sqrt(row.reduce((acc, p, i) => acc + p * OCTAVE_WEIGHTS[i], 0)));
    const total = values.reduce((a, b) => a + b, 0) || 1.0;
    return values.map((v) => v / total);
  });
  const weights = new Array(blocks.length).fill(1.0);
  if (blocks.length > 2) { weights[0] = 1.5; weights[weights.length - 1] = 1.5; }
  return scoreKey(chromas, weights);
}

// Goertzel/KK key over one decoded stretch, mirroring Python detect_key.
function detectKey(samples) {
  if (!allFinite(samples)) return null;
  const size = DECODE_RATE * KEY_WINDOW_SEC;
  const starts = [];
  for (let s = 0; s + size <= samples.length; s += size) starts.push(s);
  if (!starts.length) return null;
  let picked = starts;
  if (starts.length > MAX_KEY_WINDOWS) {
    const chosen = new Set();
    for (let i = 0; i < MAX_KEY_WINDOWS; i++) {
      chosen.add(pyRound((i * (starts.length - 1)) / (MAX_KEY_WINDOWS - 1)));
    }
    picked = [...chosen].sort((a, b) => a - b).map((i) => starts[i]);
  }
  const blocks = [];
  for (const start of picked) {
    const block = samples.slice(start, start + size);
    let energy = 0;
    for (let i = 0; i < block.length; i++) energy += block[i] * block[i];
    if (energy / size >= 1e-7) blocks.push(block);
  }
  return keyFromBlocks(blocks);
}

// ---------------------------------------------------------------------------
// Phase 18: full production BPM pipeline (window slicing + aggregation + E1),
// mirroring _window_readings/_aggregate_windows/_apply_e1_swap exactly.
// Output detail uses the same snake_case keys as Python for serialization parity.

const WINDOW_SEC = 30;
const LONG_SEC = 35;
const RESCUE_MIN_WINDOWS = 3;
const RESCUE_MIN_EVIDENCE = 2.5;
const E1_PRIOR_RATIO_MIN = 1.4;
const EDMA_MAJOR = [1.00, 0.29, 0.50, 0.40, 0.60, 0.56, 0.32, 0.80, 0.31, 0.45, 0.42, 0.39];
const EDMA_MINOR = [1.00, 0.31, 0.44, 0.58, 0.33, 0.49, 0.29, 0.78, 0.43, 0.29, 0.53, 0.32];

function confidenceLabel(confidence, bpm, contested = false, altScore = 0.0) {
  if (bpm === null || bpm === undefined) return 'insufficient';
  let label;
  if (confidence >= 0.8) label = 'high';
  else if (confidence >= 0.55) label = 'moderate';
  else if (confidence >= 0.3) label = 'low';
  else return 'insufficient';
  if (contested && altScore >= 0.85 && (label === 'high' || label === 'moderate')) return 'low';
  if (contested && label === 'high') return 'moderate';
  return label;
}

function relationship(primary, alt) {
  if (primary === null || primary === undefined || alt === null || alt === undefined || primary <= 0) return null;
  const ratio = alt / primary;
  for (const [target, label] of [[2.0, 'double-time'], [0.5, 'half-time'], [1.5, 'triplet-related'], [2.0 / 3.0, 'triplet-related']]) {
    if (Math.abs(ratio - target) <= 0.02 * target) return label;
  }
  return 'subdivision';
}

function emptyDetail() {
  return {
    bpm: null, confidence: 0.0, alt_bpm: null, contested: false, rescued: false,
    sections: [], section_times: [], candidates: [], ambiguity: 'insufficient-evidence',
    confidence_detail: { signal_quality: 0.0, evidence_strength: 0.0, candidate_separation: 0.0, section_agreement: 0.0 },
    confidence_label: 'insufficient', coverage: 0.0,
  };
}

// readings: [[startSec, windowReadingOrNull], ...] where a reading uses the
// Python window keys (bpm float, confidence, gated, evidence, strength,
// swung, rival_ratio->altRatio as rival_ratio, alt_bpm, alt_ratio, contested).
// JS detectWindow returns camelCase; normalize here at the boundary.
function normWindow(w) {
  if (!w) return null;
  return {
    bpm: w.bpm, confidence: w.confidence, evidence: w.evidence, strength: w.strength,
    gated: w.gated, swung: w.swung, alt_bpm: w.altBpm, alt_ratio: w.altRatio,
    rival_ratio: w.rivalRatio, contested: w.contested,
  };
}

function clusterWindows(windows) {
  const sorted = [...windows].sort((a, b) => a.bpm - b.bpm); // JS sort is stable, like Python's
  const clusters = [];
  for (const w of sorted) {
    const weight = Math.min(Math.max(w.strength, w.evidence || 0.0), 25.0);
    if (clusters.length && w.bpm <= (clusters[clusters.length - 1][0] / clusters[clusters.length - 1][1]) * 1.025) {
      const c = clusters[clusters.length - 1];
      c[0] += weight * w.bpm; c[1] += weight; c[2].push(w);
    } else {
      clusters.push([weight * w.bpm, weight, [w]]);
    }
  }
  clusters.sort((a, b) => b[1] - a[1]); // stable: ties keep creation order, like Python
  return clusters;
}

function aggregateWindows(rawReadings) {
  const readings = rawReadings.map(([start, w]) => [start, normWindow(w)]);
  const sections = readings.map(([, w]) => (w ? pyRound(w.bpm) : null));
  const sectionTimes = readings.map(([start]) => start + WINDOW_SEC / 2);
  const valid = readings.map(([, w]) => w).filter((w) => w && !w.gated);
  const gatedAll = readings.map(([, w]) => w).filter((w) => w && w.gated);
  const coverage = readings.length ? (valid.length + 0.5 * gatedAll.length) / readings.length : 0.0;
  if (!valid.length) {
    const gated = gatedAll.filter((w) => w.evidence >= RESCUE_MIN_EVIDENCE);
    const clusters = clusterWindows(gated);
    if (clusters.length && clusters[0][2].length >= RESCUE_MIN_WINDOWS) {
      const members = clusters[0][2];
      const weightTotal = members.reduce((a, w) => a + Math.min(w.strength, 25.0), 0);
      const bpm = pyRound(members.reduce((a, w) => a + w.bpm * Math.min(w.strength, 25.0), 0) / weightTotal);
      const meanEvidence = members.reduce((a, w) => a + w.evidence, 0) / members.length;
      const rivals = members.filter((w) => w.alt_bpm);
      let altBpm = null;
      if (rivals.length) {
        altBpm = pyRound(rivals.reduce((a, w) => a + w.alt_bpm * Math.min(w.strength, 25.0), 0)
          / rivals.reduce((a, w) => a + Math.min(w.strength, 25.0), 0));
      }
      const contested = members.some((w) => w.contested || w.rival_ratio >= 0.4);
      const confidence = Math.max(0.0, Math.min(0.49, meanEvidence / 12.0));
      const gatedTotalWeight = clusters.reduce((a, c) => a + c[1], 0);
      const candidates = [{ bpm, relationship: 'primary', score: 1.0 }];
      if (altBpm !== null) {
        candidates.push({ bpm: altBpm, relationship: relationship(bpm, altBpm), score: Math.max(...members.map((w) => w.rival_ratio)) });
      }
      const rel = altBpm !== null ? relationship(bpm, altBpm) : null;
      const ambiguity = altBpm !== null ? rel : contested ? 'subdivision' : 'none';
      const maxRival = Math.max(...members.map((w) => w.rival_ratio));
      return {
        bpm, confidence, alt_bpm: altBpm, contested, rescued: true,
        sections, section_times: sectionTimes, candidates, ambiguity,
        confidence_detail: {
          signal_quality: coverage,
          evidence_strength: Math.min(1.0, meanEvidence / 20.0),
          candidate_separation: Math.max(0.0, 1.0 - maxRival),
          section_agreement: gatedTotalWeight ? clusters[0][1] / gatedTotalWeight : 0.0,
        },
        confidence_label: confidenceLabel(confidence, bpm, contested, maxRival),
        coverage,
      };
    }
    return { ...emptyDetail(), sections, section_times: sectionTimes, coverage };
  }
  const clusters = clusterWindows(valid);
  const domBpm = clusters[0][0] / clusters[0][1];
  const domWeight = clusters[0][1];
  const totalWeight = clusters.reduce((a, c) => a + c[1], 0);
  let altBpm = null;
  let contested = false;
  let sectionDisagreement = false;
  let altScore = 0.0;
  if (clusters.length > 1 && clusters[1][1] >= 0.4 * domWeight) {
    altBpm = pyRound(clusters[1][0] / clusters[1][1]);
    contested = true;
    sectionDisagreement = true;
    altScore = domWeight ? clusters[1][1] / domWeight : 0.0;
  } else {
    const rivals = clusters[0][2].filter((w) => w.alt_bpm);
    if (rivals.length) {
      const wsum = rivals.reduce((a, w) => a + Math.min(w.strength, 25.0), 0);
      altBpm = pyRound(rivals.reduce((a, w) => a + w.alt_bpm * Math.min(w.strength, 25.0), 0) / wsum);
      contested = rivals.some((w) => w.contested);
      altScore = rivals.reduce((a, w) => a + w.alt_ratio * Math.min(w.strength, 25.0), 0) / wsum;
    }
  }
  const domConfidence = clusters[0][2].reduce((a, w) => a + w.confidence * Math.min(w.strength, 25.0), 0) / domWeight;
  const confidence = Math.max(0.0, Math.min(0.99, (domConfidence * domWeight) / totalWeight));
  const primaryBpm = pyRound(domBpm);
  const members = clusters[0][2];
  const meanEvidence = members.reduce((a, w) => a + w.evidence, 0) / members.length;
  let ambiguity;
  if (sectionDisagreement) ambiguity = 'section-disagreement';
  else if (altBpm === null) ambiguity = 'none';
  else {
    const rel = relationship(primaryBpm, altBpm);
    ambiguity = rel === 'double-time' && members.some((w) => w.swung) ? 'swing-related' : rel;
  }
  const candidates = [{ bpm: primaryBpm, relationship: 'primary', score: 1.0 }];
  if (altBpm !== null) {
    candidates.push({ bpm: altBpm, relationship: relationship(primaryBpm, altBpm), score: Math.round(altScore * 10000) / 10000 });
  }
  return {
    bpm: primaryBpm, confidence, alt_bpm: altBpm, contested, rescued: false,
    sections, section_times: sectionTimes, candidates, ambiguity,
    confidence_detail: {
      signal_quality: coverage,
      evidence_strength: Math.min(1.0, meanEvidence / 20.0),
      candidate_separation: Math.max(0.0, 1.0 - altScore),
      section_agreement: totalWeight ? domWeight / totalWeight : 0.0,
    },
    confidence_label: confidenceLabel(confidence, primaryBpm, contested, altScore),
    coverage,
  };
}

function applyE1(detailIn) {
  const detail = { ...detailIn };
  if (detail.e1_applied === true) return detail;
  const primary = detail.bpm;
  const alt = detail.alt_bpm;
  let applied = false;
  if (detail.ambiguity === 'half-time' &&
      typeof primary === 'number' && typeof alt === 'number' && primary > 0 && alt > 0) {
    const pp = tempoPrior(primary);
    const pa = tempoPrior(alt);
    if (pp > 0 && pa > 0 && pa / pp >= E1_PRIOR_RATIO_MIN) {
      detail.bpm = alt;
      detail.alt_bpm = primary;
      detail.e1_original_bpm = primary;
      applied = true;
    }
  }
  detail.e1_applied = applied;
  if (!applied) detail.e1_original_bpm = null;
  return detail;
}

function windowReadings(segments) {
  const readings = [];
  const size = WINDOW_SEC * DECODE_RATE;
  for (const [offset, samples] of segments) {
    if (!samples || samples.length === 0) continue;
    if (samples.length <= LONG_SEC * DECODE_RATE) {
      readings.push([offset, detectWindow(samples)]);
      continue;
    }
    const starts = [];
    for (let s = 0; s + size <= samples.length; s += size) starts.push(s);
    // Python: range(0, len-size+1, size) — identical bound to the loop above.
    if (samples.length - size - starts[starts.length - 1] >= 10 * DECODE_RATE) {
      starts.push(samples.length - size);
    }
    for (const start of starts) {
      readings.push([offset + start / DECODE_RATE, detectWindow(samples.slice(start, start + size))]);
    }
  }
  return readings;
}

function bpmFromSegments(segments) {
  return applyE1(aggregateWindows(windowReadings(segments)));
}

function detectBpmFull(samples) {
  const detail = bpmFromSegments([[0.0, samples]]);
  return detail.rescued ? null : detail.bpm;
}

// --- HPCP (Phase 18 WP3): radix-2 FFT + peak voting, mirroring _hpcp_chroma ---
function fftMagnitudes(frame) {
  const n = frame.length;
  const re = new Float64Array(frame);
  const im = new Float64Array(n);
  // bit reversal
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      const tr = re[i]; re[i] = re[j]; re[j] = tr;
      const ti = im[i]; im[i] = im[j]; im[j] = ti;
    }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = (-2 * Math.PI) / len;
    const wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cwr = 1, cwi = 0;
      for (let k = 0; k < len / 2; k++) {
        const ur = re[i + k], ui = im[i + k];
        const vr = re[i + k + len / 2] * cwr - im[i + k + len / 2] * cwi;
        const vi = re[i + k + len / 2] * cwi + im[i + k + len / 2] * cwr;
        re[i + k] = ur + vr; im[i + k] = ui + vi;
        re[i + k + len / 2] = ur - vr; im[i + k + len / 2] = ui - vi;
        const nwr = cwr * wr - cwi * wi;
        cwi = cwr * wi + cwi * wr;
        cwr = nwr;
      }
    }
  }
  const mags = new Float64Array(n / 2 + 1);
  for (let i = 0; i < mags.length; i++) mags[i] = Math.hypot(re[i], im[i]);
  return mags;
}

const HPCP_FRAME = 4096;
const HPCP_HOP = 2048;
const HPCP_HANN = new Float64Array(HPCP_FRAME);
for (let i = 0; i < HPCP_FRAME; i++) {
  HPCP_HANN[i] = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (HPCP_FRAME - 1));
}

function hpcpChroma(segments, shouldCancel) {
  const first = segments.find(([, s]) => s && s.length);
  if (!first) return null;
  const src = first[1];
  const xLen = Math.min(src.length, DECODE_RATE * 60);
  const x = new Float64Array(xLen);
  for (let i = 0; i < xLen; i++) x[i] = src[i];
  if (!allFinite(x)) return null; // numpy path: NaN spec -> no peaks -> no frames
  const chroma = new Array(12).fill(0.0);
  let frames = 0;
  const frame = new Float64Array(HPCP_FRAME);
  let frameIter = 0;
  for (let start = 0; start < Math.max(0, x.length - HPCP_FRAME); start += HPCP_HOP) {
    // Cooperative cancellation point (worker): checked every 32 frames.
    if (shouldCancel && (++frameIter % 32 === 0) && shouldCancel()) {
      const err = new Error('cancelled');
      err.cancelled = true;
      throw err;
    }
    for (let i = 0; i < HPCP_FRAME; i++) frame[i] = x[start + i] * HPCP_HANN[i];
    const spec = fftMagnitudes(frame);
    let specMax = 0;
    for (let i = 0; i < spec.length; i++) if (spec[i] > specMax) specMax = spec[i];
    if (spec.length < 3 || specMax <= 0) continue;
    const peaks = [];
    for (let i = 1; i < spec.length - 1; i++) {
      if (spec[i] > spec[i - 1] && spec[i] >= spec[i + 1]) {
        const freq = (i * DECODE_RATE) / HPCP_FRAME;
        if (freq >= 20.0 && freq <= 3500.0) peaks.push(i);
      }
    }
    peaks.sort((a, b) => spec[b] - spec[a]); // stable, like Python
    const acc = new Array(12).fill(0.0);
    for (const pi of peaks.slice(0, 60)) {
      const baseFreq = (pi * DECODE_RATE) / HPCP_FRAME;
      for (let h = 1; h <= 4; h++) {
        const freq = baseFreq * h;
        if (freq >= DECODE_RATE / 2) break;
        const midi = 69 + 12 * Math.log2(freq / 440.0);
        const nearest = pyRound(midi);
        const frac = Math.abs(midi - nearest);
        const weight = (spec[pi] / h) * (1.0 - frac);
        acc[((nearest % 12) + 12) % 12] += weight;
        acc[(((nearest - 1) % 12) + 12) % 12] += weight * frac * 0.5;
        acc[(((nearest + 1) % 12) + 12) % 12] += weight * frac * 0.5;
      }
    }
    const total = acc.reduce((a, b) => a + b, 0);
    if (total > 0) {
      for (let i = 0; i < 12; i++) chroma[i] += acc[i] / total;
      frames++;
    }
  }
  if (!frames) return null;
  for (let i = 0; i < 12; i++) chroma[i] /= frames;
  const total = chroma.reduce((a, b) => a + b, 0) || 1.0;
  return chroma.map((v) => v / total);
}

function scoreKeyDetailed(chromas, weights, majorProfile, minorProfile) {
  const weightTotal = weights.reduce((a, b) => a + b, 0);
  const scores = new Map();
  for (let tonic = 0; tonic < 12; tonic++) {
    for (const [mode, profile] of [['', majorProfile], ['m', minorProfile]]) {
      let total = 0;
      for (let w = 0; w < chromas.length; w++) {
        const chroma = chromas[w];
        const rotated = chroma.slice(tonic).concat(chroma.slice(0, tonic));
        total += weights[w] * correlate(rotated, profile);
      }
      scores.set(`${tonic}${mode}`, total / weightTotal);
    }
  }
  let tonic = 0, second = -1;
  for (let t = 1; t < 12; t++) {
    const s = Math.max(scores.get(`${t}`), scores.get(`${t}m`));
    const sBest = Math.max(scores.get(`${tonic}`), scores.get(`${tonic}m`));
    const sSecond = second < 0 ? -Infinity : Math.max(scores.get(`${second}`), scores.get(`${second}m`));
    if (s > sBest) { second = tonic; tonic = t; }
    else if (s > sSecond) second = t;
  }
  const tonicScore = (t) => Math.max(scores.get(`${t}`), scores.get(`${t}m`));
  const margins = { tonic_margin: tonicScore(tonic) - tonicScore(second) };
  if (margins.tonic_margin < KEY_TONIC_MARGIN) return { key: null, reason: 'tonic_margin', margins };
  const majorScore = scores.get(`${tonic}`);
  const minorScore = scores.get(`${tonic}m`);
  margins.mode_margin = Math.abs(majorScore - minorScore);
  if (margins.mode_margin < KEY_MODE_MARGIN) return { key: null, reason: 'mode_margin', margins };
  const mode = majorScore > minorScore ? '' : 'm';
  margins.fit = scores.get(`${tonic}${mode}`);
  if (margins.fit < KEY_MIN_FIT) return { key: null, reason: 'min_fit', margins };
  return { key: PITCHES[tonic] + mode, reason: 'answered', margins };
}

function fallbackBlocks(segments) {
  const size = DECODE_RATE * KEY_WINDOW_SEC;
  let blocks = [];
  for (const [, samples] of segments) {
    for (let start = 0; start + size <= samples.length; start += size) {
      const block = samples.slice(start, start + size);
      let energy = 0;
      for (let i = 0; i < block.length; i++) energy += block[i] * block[i];
      if (energy / size >= 1e-7) blocks.push(block);
    }
  }
  if (blocks.length > MAX_KEY_WINDOWS) {
    const chosen = new Set();
    for (let i = 0; i < MAX_KEY_WINDOWS; i++) {
      chosen.add(pyRound((i * (blocks.length - 1)) / (MAX_KEY_WINDOWS - 1)));
    }
    blocks = [...chosen].sort((a, b) => a - b).map((i) => blocks[i]);
  }
  return blocks;
}

function fallbackKeyDetailed(segments) {
  const blocks = fallbackBlocks(segments);
  if (!blocks.length) return { key: null, reason: 'no_blocks', margins: {} };
  const chromas = blocks.map((block) => {
    const powers = octavePowers(block);
    const values = powers.map((row) =>
      Math.sqrt(row.reduce((acc, p, i) => acc + p * OCTAVE_WEIGHTS[i], 0)));
    const total = values.reduce((a, b) => a + b, 0) || 1.0;
    return values.map((v) => v / total);
  });
  const weights = new Array(blocks.length).fill(1.0);
  if (blocks.length > 2) { weights[0] = 1.5; weights[weights.length - 1] = 1.5; }
  return scoreKeyDetailed(chromas, weights, KK_MAJOR, KK_MINOR);
}

// Pre-registered Policy C constants (Phase 17) — experimental paths only.
const POLICY_C = { tonic_margin: 0.10, mode_margin: 0.03, fit: 0.55 };
function policyCAccepts(margins) {
  return (margins.tonic_margin || 0) >= POLICY_C.tonic_margin &&
    (margins.mode_margin || 0) >= POLICY_C.mode_margin &&
    (margins.fit || 0) >= POLICY_C.fit;
}

// Production key over segments. policy: 'A' (default, authoritative mirror),
// 'B'/'C' experimental fallbacks on HPCP refusal — never wired to production.
function detectKeySegments(segments, policy = 'A', shouldCancel) {
  const clean = segments.filter(([, s]) => s && s.length && allFinite(s));
  if (!clean.length) return null;
  let chroma = null;
  try {
    chroma = hpcpChroma(clean, shouldCancel);
  } catch (e) {
    if (e && e.cancelled) throw e;
    chroma = null;
  }
  if (chroma) {
    const verdict = scoreKeyDetailed([chroma], [1.0], EDMA_MAJOR, EDMA_MINOR);
    if (verdict.key !== null || policy === 'A') return verdict.key;
    if (policy === 'B') return fallbackKeyDetailed(clean).key;
    if (policy === 'C') {
      const fb = fallbackKeyDetailed(clean);
      return fb.key !== null && policyCAccepts(fb.margins) ? fb.key : null;
    }
    return verdict.key;
  }
  return fallbackKeyDetailed(clean).key;
}

function analyseSegmentsJs(segments) {
  const tempo = bpmFromSegments(segments);
  const key = detectKeySegments(segments, 'A');
  return { tempo, key, camelot: camelotKey(key) };
}

const AudioCorePortable = {
  DECODE_RATE, WINDOW_SEC, LONG_SEC, PITCHES, camelotKey, readWav16, rmsEnvelope, goertzelMag,
  detectWindow, detectBpm, detectKey, octavePowers, pyRound, allFinite,
  windowReadings, aggregateWindows, applyE1, bpmFromSegments, detectBpmFull,
  hpcpChroma, fftMagnitudes, scoreKeyDetailed, fallbackKeyDetailed,
  detectKeySegments, analyseSegmentsJs, POLICY_C, policyCAccepts,
};
// UMD-lite: CommonJS (Node tests) or browser global (Worker importScripts).
if (typeof module !== 'undefined' && module.exports) {
  module.exports = AudioCorePortable;
}
if (typeof globalThis !== 'undefined') {
  globalThis.AudioCorePortable = AudioCorePortable;
}
