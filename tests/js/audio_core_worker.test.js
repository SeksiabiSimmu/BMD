'use strict';
// Phase 19 WP3: Worker lifecycle tests driving the real worker glue with a
// fake post sink (same handleMessage path the browser Worker entry uses).
const { test } = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const core = require('./audio_core_portable');
const worker = require('./audio_core_worker');

const GOLDEN_DIR = path.join(__dirname, '..', 'fixtures', 'golden');

function loadWav(name) {
  return core.readWav16(fs.readFileSync(path.join(GOLDEN_DIR, name))).samples;
}

function sink() {
  const msgs = [];
  return { msgs, post: (m) => msgs.push(m) };
}

const analyse = (jobId, samples) => ({
  type: 'analyse', jobId, contractVersion: worker.LEGACY_VERSION,
  segments: [[0.0, samples]],
});

test('analyse returns typed result with snake_case tempo detail', async () => {
  const state = worker.createState();
  const { msgs, post } = sink();
  await worker.handleMessage(analyse('job-1', loadWav('bpm-four_floor-120.wav')), post, state);
  assert.strictEqual(msgs.length, 1);
  assert.strictEqual(msgs[0].type, 'result');
  assert.strictEqual(msgs[0].jobId, 'job-1');
  assert.strictEqual(msgs[0].contractVersion, worker.CONTRACT_VERSION);
  assert.strictEqual(msgs[0].result.tempo.bpm, 120);
  assert.ok('e1_applied' in msgs[0].result.tempo);
  assert.ok('camelot' in msgs[0].result);
});

test('version mismatch is an explicit error, no analysis', async () => {
  const { msgs, post } = sink();
  const msg = analyse('job-v', loadWav('bpm-four_floor-120.wav'));
  msg.contractVersion = 999;
  await worker.handleMessage(msg, post, worker.createState());
  assert.strictEqual(msgs[0].code, 'version_mismatch');
});

test('malformed messages get bad_request with jobId preserved', async () => {
  const { msgs, post } = sink();
  await worker.handleMessage(
    { type: 'analyse', jobId: 'job-bad', contractVersion: worker.LEGACY_VERSION }, post, worker.createState());
  assert.strictEqual(msgs[0].code, 'bad_request');
  assert.strictEqual(msgs[0].jobId, 'job-bad');
  await worker.handleMessage({ type: 'nope', jobId: 'job-x' }, post, worker.createState());
  assert.strictEqual(msgs[1].code, 'bad_request');
});

test('cancel before start prevents analysis; state recovers for next job', async () => {
  const state = worker.createState();
  const { msgs, post } = sink();
  const pending = worker.handleMessage(analyse('job-cancel', loadWav('bpm-four_floor-120.wav')), post, state);
  worker.handleMessage({ type: 'cancel', jobId: 'job-cancel' }, post, state);
  await pending;
  assert.strictEqual(msgs.length, 1);
  assert.strictEqual(msgs[0].code, 'cancelled');
  // Same worker state serves the next job normally (reinitialisation-free recovery).
  await worker.handleMessage(analyse('job-next', loadWav('bpm-four_floor-120.wav')), post, state);
  assert.strictEqual(msgs[1].type, 'result');
  assert.strictEqual(msgs[1].result.tempo.bpm, 120);
});

test('concurrent jobs are sequential and independent', async () => {
  const state = worker.createState();
  const { msgs, post } = sink();
  const a = worker.handleMessage(analyse('job-a', loadWav('bpm-four_floor-120.wav')), post, state);
  const b = worker.handleMessage(analyse('job-b', loadWav('key-major-C.wav')), post, state);
  await Promise.all([a, b]);
  assert.strictEqual(msgs.length, 2);
  assert.strictEqual(msgs[0].jobId, 'job-a');
  assert.strictEqual(msgs[1].jobId, 'job-b');
  assert.strictEqual(msgs[1].result.key, 'C');
});

test('phase20 v2: raw stereo channels are preprocessed in-worker', async () => {
  const { msgs, post } = sink();
  const mono = loadWav('bpm-four_floor-120.wav'); // 8000 Hz already
  await worker.handleMessage({
    type: 'analyse', jobId: 'job-v2', contractVersion: worker.CONTRACT_VERSION,
    sampleRate: 8000, channels: [mono],
  }, post, worker.createState());
  assert.strictEqual(msgs[0].type, 'result');
  assert.strictEqual(msgs[0].result.tempo.bpm, 120);
  // v2 without channels is a bad request, not a silent fallback to v1 shape
  await worker.handleMessage({
    type: 'analyse', jobId: 'job-v2bad', contractVersion: worker.CONTRACT_VERSION,
    segments: [[0.0, mono]],
  }, post, worker.createState());
  assert.strictEqual(msgs[1].code, 'bad_request');
});

test('unreadable segments produce a refusal result, not an exception', async () => {
  const { msgs, post } = sink();
  await worker.handleMessage(
    { type: 'analyse', jobId: 'job-empty', contractVersion: worker.LEGACY_VERSION, segments: [] },
    post, worker.createState());
  assert.strictEqual(msgs[0].type, 'result');
  assert.strictEqual(msgs[0].result.tempo.bpm, null);
  assert.strictEqual(msgs[0].result.key, null);
});
