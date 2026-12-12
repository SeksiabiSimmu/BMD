"""Phase 14 WP1: generate golden fixtures for cross-runtime parity.

Signals come from the established synthetic generators in tests/audit_bpm_key.py
(bpm_signal / _prog with their fixed seeds) — the same generator-parameter
truth the synthetic audit scores against. Each signal is written as a
16-bit PCM mono WAV at the detector rate (8000 Hz), then READ BACK from the
written WAV (int16/32768) and scored by the production Python detectors, so
`python_got` is the established behaviour on exactly the bytes every runtime
will consume — never re-derived per runtime, never hand-edited.

Update policy: regenerating is explicit (`python scripts/make_phase14_golden.py`),
and the diff (WAVs + golden.json) must be reviewed like code. A regeneration
that changes python_got means detector behaviour changed — that is a finding
to explain in the commit/PR, not a fixture to silently refresh.
tests/test_phase14.py::GoldenRegenerationTests pins regeneration == committed
fixtures byte-for-byte, which fails loudly if detectors or generators drift.
"""
import argparse
import hashlib
import json
import pathlib
import random
import struct
import sys
import wave

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'tests'))
import audio_core as ac  # noqa: E402
import audit_bpm_key as audit  # noqa: E402

SR = ac.DECODE_RATE
OUT = ROOT / 'tests' / 'fixtures' / 'golden'


def _write_wav(path, samples):
    frames = struct.pack(f'<{len(samples)}h',
                         *[max(-32768, min(32767, round(v * 32768))) for v in samples])
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(frames)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_wav(path):
    with wave.open(str(path), 'rb') as w:
        raw = w.readframes(w.getnframes())
    return [v / 32768.0 for v in struct.unpack(f'<{len(raw) // 2}h', raw)]


def bpm_cases():
    cases = []
    for bpm in (60, 90, 120, 128, 174, 240):
        cases.append((f'bpm-four_floor-{bpm}', audit.bpm_signal(bpm, 'four_floor', seconds=15), bpm))
    for pattern, bpm in [('edm_hats', 128), ('edm_hats', 85), ('rock', 120), ('hiphop', 90),
                         ('hiphop_hats', 90), ('swung_eighths', 89), ('syncopated_eighths', 120),
                         ('dnb', 174), ('dnb_hats', 174), ('sparse_half', 140), ('pad_only', 100)]:
        cases.append((f'bpm-{pattern}-{bpm}', audit.bpm_signal(bpm, pattern, seconds=15), bpm))
    rng = random.Random(3)
    cases.append(('bpm-white-noise', [rng.uniform(-1, 1) for _ in range(SR * 15)], None))
    cases.append(('bpm-silence', [0.0] * (SR * 15), None))
    cases.append(('bpm-dc', [0.5] * (SR * 15), None))
    cases.append(('bpm-short-1s', audit.bpm_signal(120, 'four_floor', seconds=1), 120))
    # --- Phase 19 WP5 extended difficult cases (generation truth labels what was
    # constructed; python_got records whatever production actually says) ---
    drift = [0.0] * (SR * 30)
    t, bpm_now = 0.0, 118.0
    while t < 29:
        audit._kick(drift, int(t * SR))
        t += 60.0 / bpm_now
        bpm_now = min(122.0, 118.0 + t / 30 * 4)
    cases.append(('bpm-ext-drift-118-122', drift, 120))
    cases.append(('bpm-ext-change-120-140',
                  audit.bpm_signal(120, 'four_floor', seconds=15)
                  + audit.bpm_signal(140, 'four_floor', seconds=15), '120_to_140'))
    cases.append(('bpm-ext-competing-120-60',
                  audit.bpm_signal(120, 'four_floor', seconds=15)
                  + audit.bpm_signal(60, 'four_floor', seconds=15), '120_and_60'))
    cases.append(('bpm-ext-swing-hiphop-90', audit.bpm_signal(90, 'hiphop', seconds=15, swing=0.3), 90))
    cases.append(('bpm-ext-silence-intro-128',
                  [0.0] * (SR * 10) + audit.bpm_signal(128, 'four_floor', seconds=15), 128))
    heavy = audit.bpm_signal(128, 'four_floor', seconds=15)
    rng_h = random.Random(9)
    for at in range(0, len(heavy), SR // 4):
        audit._noise_burst(heavy, at, 0.03, 0.5, rng_h, 120)
    cases.append(('bpm-ext-transient-heavy-128', heavy, 128))
    cases.append(('bpm-ext-very-short-0.5s', audit.bpm_signal(120, 'four_floor', seconds=1)[:SR // 2], 120))
    return cases


def _harmonic_minor(root):
    buf = [0.0] * (SR * 16)
    base = 36 + root
    for ci, (off, tri) in enumerate([(0, (0, 3, 7)), (5, (0, 3, 7)), (7, (0, 4, 7)), (0, (0, 3, 7))]):
        for j, iv in enumerate(tri):
            audit._note(buf, ci * 4 + j * 0.05, 4, base + 12 + off + iv, 0.2)
        audit._note(buf, ci * 4, 4, base + off, 0.3, (1.0, 0.4, 0.2))
    return buf


def key_cases():
    cases = []
    for root in range(12):
        cases.append((f'key-major-{audit.NAMES[root]}', audit._prog(root, 'major'), audit.NAMES[root]))
    for root in range(12):
        cases.append((f'key-minor-{audit.NAMES[root]}m', audit._prog(root, 'minor'), audit.NAMES[root] + 'm'))
    cases.append(('key-bass-heavy-C', audit._prog(0, 'major', bass_amp=0.55, chord_amp=0.08), 'C'))
    cases.append(('key-bass-heavy-Am', audit._prog(9, 'minor', bass_amp=0.55, chord_amp=0.08), 'Am'))
    cases.append(('key-percussive-G', audit._prog(7, 'major', noise_bpm=128), 'G'))
    cases.append(('key-harmonic-minor-Am', _harmonic_minor(9), 'Am'))
    buf = [0.0] * (SR * 16)
    for iv in (0, 4, 7):
        audit._note(buf, 0, 16, 48 + iv, 0.25)
    audit._note(buf, 0, 16, 36, 0.3, (1.0, 0.4, 0.2))
    cases.append(('key-single-triad-C', buf, 'C'))
    cases.append(('key-silence', [0.0] * (SR * 16), None))
    rng = random.Random(5)
    cases.append(('key-white-noise', [rng.uniform(-1, 1) for _ in range(SR * 16)], None))
    # --- Phase 19 WP5 extended difficult key cases ---
    # Dorian scale melody over a D pedal: generation truth is modal; the
    # production detector speaks major/minor only — record divergence honestly.
    dorian = [0.0] * (SR * 16)
    for i, iv in enumerate([0, 2, 3, 5, 7, 9, 10, 12, 10, 9, 7, 5, 3, 2, 0] * 2):
        audit._note(dorian, i * 0.5, 0.5, 50 + iv, 0.25)
    audit._note(dorian, 0, 16, 38, 0.3, (1.0, 0.4, 0.2))
    cases.append(('key-ext-dorian-D', dorian, 'D dorian'))
    # Relative major/minor ambiguity: alternate C-major and A-minor triads evenly.
    amb = [0.0] * (SR * 16)
    for ci in range(8):
        root = 36 + (0 if ci % 2 == 0 else 9)
        tri = (0, 4, 7) if ci % 2 == 0 else (0, 3, 7)
        audit._note(amb, ci * 2, 2, root, 0.3, (1.0, 0.4, 0.2))
        for j, iv in enumerate(tri):
            audit._note(amb, ci * 2 + j * 0.05, 2, root + 12 + iv, 0.2)
    cases.append(('key-ext-ambiguous-C-Am', amb, 'ambiguous'))
    # Weak harmonic content: quiet single-template melody, no bass/chord stack.
    weak = [0.0] * (SR * 16)
    for i, iv in enumerate([0, 2, 4, 5, 7, 9, 11, 12, 11, 9, 7, 5, 4, 2, 0] * 2):
        audit._note(weak, i * 0.5, 0.5, 60 + iv, 0.05)
    cases.append(('key-ext-weak-C', weak, 'C'))
    # Low-frequency dominated: sub root + fifth only, quiet upper partials.
    low = [0.0] * (SR * 16)
    audit._note(low, 0, 16, 36, 0.4, (1.0, 0.15))
    audit._note(low, 0, 16, 43, 0.25, (1.0, 0.15))
    cases.append(('key-ext-lowfreq-C', low, 'C'))
    # Modulation C -> G halfway (recorded behaviour, not scored truth).
    cases.append(('key-ext-modulation-C-G', audit._prog(0, 'major') + audit._prog(7, 'major'), 'C-or-G'))
    return cases


def build(out_dir):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for cid, signal, expected in bpm_cases():
        path = out_dir / f'{cid}.wav'
        digest = _write_wav(path, signal)
        samples = _read_wav(path)  # score exactly what other runtimes will decode
        detail = ac.detect_bpm_detailed(samples)
        records.append({'id': cid, 'kind': 'bpm', 'file': path.name, 'sha256': digest,
                        'generation_expected': expected,
                        'python_got': detail['bpm'],
                        'python_confidence': round(detail['confidence'], 4),
                        'python_alt_bpm': detail['alt_bpm']})
    for cid, signal, expected in key_cases():
        path = out_dir / f'{cid}.wav'
        digest = _write_wav(path, signal)
        samples = _read_wav(path)
        records.append({'id': cid, 'kind': 'key', 'file': path.name, 'sha256': digest,
                        'generation_expected': expected,
                        # Goertzel/KK fallback is the portable comparator; production HPCP recorded too.
                        'python_fallback_key': ac.detect_key(samples),
                        'python_production_key': ac.detect_key_segments([(0.0, samples)])})
    doc = {
        'version': 1,
        'generated_by': 'scripts/make_phase14_golden.py',
        'estimator_rate_hz': SR,
        'note': ('Established Python behaviour on the exact WAV bytes (16-bit quantization '
                 'included). generation_expected is the synthetic construction truth; '
                 'python_got/python_*_key are snapshots to parity-test other runtimes '
                 'against — not accuracy claims. Regenerate explicitly and review diffs.'),
        'cases': records,
    }
    (out_dir / 'golden.json').write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default=str(OUT))
    args = ap.parse_args(argv)
    doc = build(args.out)
    bpm = [c for c in doc['cases'] if c['kind'] == 'bpm']
    key = [c for c in doc['cases'] if c['kind'] == 'key']
    print(f"golden: {len(doc['cases'])} cases ({len(bpm)} bpm, {len(key)} key) -> {args.out}")
    print(f"bpm python==generation: {sum(1 for c in bpm if c['python_got'] == c['generation_expected'])}/{len(bpm)}")
    print(f"key fallback==generation: {sum(1 for c in key if c['python_fallback_key'] == c['generation_expected'])}/{len(key)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
