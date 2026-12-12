'use strict';
/**
 * Browser Worker glue for the portable Audio Core (Phase 19 WP3) — EXPERIMENTAL.
 *
 * Message contract (versioned):
 *   in : v1 {type:'analyse', jobId, contractVersion:1, segments:[[offsetSec, Float32Array], ...]}
 *        v2 {type:'analyse', jobId, contractVersion:2, sampleRate, channels:[Float32Array, ...]}
 *             (worker preprocesses: mean downmix + windowed-sinc to 8000 Hz, Phase 20)
 *        {type:'cancel', jobId}
 *   out: {type:'result', jobId, contractVersion, result:{tempo,key,camelot}}
 *        {type:'error', jobId, contractVersion, code, message}
 *        code ∈ bad_request | version_mismatch | cancelled | analysis_error
 *
 * Lifecycle: worker is stateless between jobs except the cancelled-set;
 * analyse jobs run sequentially in arrival order (a cancel for a queued job
 * takes effect when its turn starts). Cooperative cancellation is checked
 * between BPM windows (macrotask-sliced) and every 32 HPCP frames; a single
 * HPCP pass is otherwise atomic (~50 ms) — documented granularity, not a bug.
 * Buffers arrive by transfer where the caller supports it; the worker never
 * retains segment references after responding.
 *
 * Runs as a classic browser Worker (importScripts the portable core) and as a
 * Node module for lifecycle tests (`handleMessage` with a fake post sink).
 */
const CONTRACT_VERSION = 3; // v3: worker preprocessing with swr-matched resampler; v1/v2 still accepted
const LEGACY_VERSION = 1;
const SINC_VERSION = 2;

let CORE = (typeof globalThis !== 'undefined' && globalThis.AudioCorePortable) || null;
let PRE = (typeof globalThis !== 'undefined' && globalThis.AudioPreprocess) || null;
if (typeof require === 'function') {
  if (!CORE) CORE = require('./audio_core_portable');
  if (!PRE) PRE = require('./audio_preprocess');
  require('./ffmpeg_resample_kernel'); // sets globalThis.SWR_KERNELS_48K_8K
}

function createState() {
  return { cancelled: new Set(), queue: Promise.resolve() };
}

function windowSlices(segments, core) {
  // Mirrors _window_readings slicing; returns [[startSec, samples], ...] windows.
  const size = core.WINDOW_SEC * core.DECODE_RATE;
  const out = [];
  for (const [offset, samples] of segments) {
    if (!samples || samples.length === 0) continue;
    if (samples.length <= core.LONG_SEC * core.DECODE_RATE) {
      out.push([offset, samples]);
      continue;
    }
    const starts = [];
    for (let s = 0; s + size <= samples.length; s += size) starts.push(s);
    if (samples.length - size - starts[starts.length - 1] >= 10 * core.DECODE_RATE) {
      starts.push(samples.length - size);
    }
    for (const start of starts) {
      out.push([offset + start / core.DECODE_RATE, samples.slice(start, start + size)]);
    }
  }
  return out;
}

async function runJob(msg, post, state) {
  const jobId = msg.jobId;
  const fail = (code, message) => post({ type: 'error', jobId, contractVersion: CONTRACT_VERSION, code, message });
  if (state.cancelled.has(jobId)) {
    state.cancelled.delete(jobId);
    return fail('cancelled', 'job cancelled before start');
  }
  try {
    const core = CORE;
    const windows = windowSlices(msg.segments, core);
    const readings = [];
    for (const [startSec, samples] of windows) {
      readings.push([startSec, core.detectWindow(samples)]);
      if (state.cancelled.has(jobId)) {
        state.cancelled.delete(jobId);
        return fail('cancelled', 'cancelled during BPM windows');
      }
      // Yield between windows so cancel/other messages can be delivered.
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
    if (state.cancelled.has(jobId)) {
      state.cancelled.delete(jobId);
      return fail('cancelled', 'cancelled before key analysis');
    }
    const tempo = core.applyE1(core.aggregateWindows(readings));
    let key = null;
    try {
      key = core.detectKeySegments(msg.segments, 'A', () => state.cancelled.has(jobId));
    } catch (e) {
      if (e && e.cancelled) {
        state.cancelled.delete(jobId);
        return fail('cancelled', 'cancelled during key analysis');
      }
      throw e;
    }
    if (state.cancelled.has(jobId)) {
      state.cancelled.delete(jobId);
      return fail('cancelled', 'cancelled before result');
    }
    post({
      type: 'result', jobId, contractVersion: CONTRACT_VERSION,
      result: { tempo, key, camelot: core.camelotKey(key) },
    });
  } catch (e) {
    fail('analysis_error', String((e && e.message) || e));
  }
}

function handleMessage(msg, post, state) {
  const st = state || createState();
  if (!msg || typeof msg !== 'object' || typeof msg.type !== 'string') {
    post({ type: 'error', jobId: null, contractVersion: CONTRACT_VERSION, code: 'bad_request', message: 'malformed message' });
    return Promise.resolve();
  }
  if (msg.type === 'cancel') {
    if (msg.jobId !== undefined && msg.jobId !== null) st.cancelled.add(msg.jobId);
    return Promise.resolve();
  }
  if (msg.type !== 'analyse') {
    post({ type: 'error', jobId: msg.jobId || null, contractVersion: CONTRACT_VERSION, code: 'bad_request', message: `unknown message type ${msg.type}` });
    return Promise.resolve();
  }
  if (msg.contractVersion !== CONTRACT_VERSION && msg.contractVersion !== SINC_VERSION && msg.contractVersion !== LEGACY_VERSION) {
    post({ type: 'error', jobId: msg.jobId || null, contractVersion: CONTRACT_VERSION, code: 'version_mismatch', message: `expected contractVersion ${CONTRACT_VERSION} (or legacy ${SINC_VERSION}/${LEGACY_VERSION})` });
    return Promise.resolve();
  }
  if (msg.contractVersion === SINC_VERSION || msg.contractVersion === CONTRACT_VERSION) {
    // v2: mean downmix + windowed-sinc. v3: mean downmix + swr-matched resampler (48000->8000; falls back to sinc at other rates).
    if (!Array.isArray(msg.channels) || typeof msg.sampleRate !== 'number') {
      post({ type: 'error', jobId: msg.jobId || null, contractVersion: CONTRACT_VERSION, code: 'bad_request', message: 'v2/v3 requires channels[] and sampleRate' });
      return Promise.resolve();
    }
    const useSwr = msg.contractVersion === CONTRACT_VERSION && msg.sampleRate === 48000;
    msg.segments = [[0.0, PRE.preprocess(msg.channels, msg.sampleRate,
      { downmix: 'mean', resampler: useSwr ? 'swrmatch' : 'sinc' })]];
  } else if (!Array.isArray(msg.segments)) {
    post({ type: 'error', jobId: msg.jobId || null, contractVersion: CONTRACT_VERSION, code: 'bad_request', message: 'segments must be an array' });
    return Promise.resolve();
  }
  // Sequential queue: jobs cannot corrupt each other's state; a cancel queued
  // behind a running job takes effect at slice boundaries or before start.
  const run = st.queue.then(() => runJob(msg, post, st));
  st.queue = run.catch(() => {});
  return run;
}

// Browser Worker entry point (classic worker: importScripts sibling core file).
if (typeof self !== 'undefined' && typeof self.addEventListener === 'function' && typeof importScripts === 'function') {
  importScripts('audio_core_portable.js', 'audio_preprocess.js', 'ffmpeg_resample_kernel.js');
  CORE = globalThis.AudioCorePortable;
  PRE = globalThis.AudioPreprocess;
  const state = createState();
  self.addEventListener('message', (event) => {
    handleMessage(event.data, (m) => self.postMessage(m), state);
  });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { CONTRACT_VERSION, LEGACY_VERSION, SINC_VERSION, handleMessage, createState, windowSlices };
}
