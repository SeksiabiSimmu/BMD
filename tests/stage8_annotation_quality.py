"""Stage 8 annotation quality analytics: record validation + inter-annotator agreement.

Pure functions over annotation dicts (schema evaluations/stage8-annotation-schema.json).
No detector involvement. Agreement statistics refuse to report on insufficient
paired data instead of producing misleading numbers. CLI:
  python tests/stage8_annotation_quality.py --annotations a1.json [a2.json ...] \
      --corpus-manifest evaluations/stage7-corpus-manifest.json --out report.json
"""
import argparse
import json
import math
import pathlib
from collections import Counter, defaultdict

MIN_PAIRED = 10
TONICS = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
PC = {n: i for i, n in enumerate(TONICS)}
PC.update({'Db': 1, 'Eb': 3, 'Gb': 6, 'Ab': 8, 'Bb': 10})
MODES = ('major', 'minor', 'dorian', 'phrygian', 'lydian', 'mixolydian', 'aeolian',
         'locrian', 'ambiguous', 'atonal', 'cannot_determine', 'unknown')


def validate_record(rec, corpus_by_id):
    """Schema/provenance validation. Returns list of problem strings (empty = valid)."""
    problems = []
    if rec.get('schema_version') != 'stage8-annotation-v1':
        problems.append('schema_version must be stage8-annotation-v1')
    entry = corpus_by_id.get(rec.get('track_id'))
    if entry is None:
        problems.append(f"unknown track_id {rec.get('track_id')!r}")
        return problems
    if rec.get('audio_sha256') != entry['sha256']:
        problems.append('audio_sha256 does not match the corpus manifest')
    if rec.get('original_partition') not in ('dev', 'validation'):
        problems.append('original_partition must be dev or validation (confirmation is locked)')
    if rec.get('original_partition') != entry['partition']:
        problems.append('original_partition does not match the corpus manifest')
    prior = rec.get('prior_knowledge') or {}
    if prior.get('saw_detector_predictions'):
        problems.append('saw_detector_predictions must be false for blind annotation')
    if prior.get('saw_reference_labels'):
        problems.append('saw_reference_labels must be false for blind annotation')
    if not rec.get('annotator_id') or not rec.get('session_id'):
        problems.append('annotator_id and session_id are required')
    if 'guideline_version' in rec and not (isinstance(rec.get('guideline_version'), str)
                                            and rec['guideline_version'].strip()):
        problems.append('guideline_version must be a non-empty string when present')
    if rec.get('status') == 'completed' and not rec.get('annotated_at'):
        problems.append('completed requires annotated_at timestamp')
    if rec.get('status') not in (None, 'not_started', 'in_progress', 'completed',
                                  'needs_review', 'adjudicated', 'unusable_audio'):
        problems.append(f"invalid status {rec.get('status')!r}")
    _bpm, _key = rec.get('bpm') or {}, rec.get('key') or {}
    for _f in ('primary_bpm', 'alternative_bpm', 'store_convention_bpm'):
        _v = _bpm.get(_f)
        if _v is not None and (isinstance(_v, bool) or not isinstance(_v, (int, float))
                                or not 30 <= float(_v) <= 400):
            problems.append(f'bpm.{_f} must be a number in [30, 400] or null')
    for _src, _f in ((_bpm, 'confidence'), (_key, 'confidence')):
        _v = _src.get(_f)
        if _v is not None and (isinstance(_v, bool) or not isinstance(_v, int) or not 1 <= _v <= 5):
            problems.append('confidence must be an integer in [1, 5]')
    if rec.get('status') == 'completed':
        if not rec.get('listening_completed'):
            problems.append('completed requires listening_completed')
        bpm, key = rec.get('bpm') or {}, rec.get('key') or {}
        if bpm.get('primary_bpm') is None:
            problems.append('completed requires bpm.primary_bpm')
        if key.get('mode') not in MODES:
            problems.append(f"invalid key.mode {key.get('mode')!r}")
        elif key.get('mode') not in ('cannot_determine', 'atonal', 'ambiguous', 'unknown') \
                and key.get('tonic') not in PC:
            problems.append('completed with a determinate mode requires a tonic')
    return problems


def _pairs(records):
    """{(track, annotator_a): record} → per-track lists of (annotator, record)."""
    by_track = defaultdict(list)
    seen = set()
    duplicates = []
    for rec in records:
        k = (rec.get('track_id'), rec.get('annotator_id'))
        if k in seen:
            duplicates.append(k)
            continue
        seen.add(k)
        by_track[rec.get('track_id')].append(rec)
    return by_track, duplicates


def cohen_kappa(a_labels, b_labels):
    n = len(a_labels)
    if not n:
        return None
    agree = sum(1 for x, y in zip(a_labels, b_labels) if x == y) / n
    ca, cb = Counter(a_labels), Counter(b_labels)
    pe = sum((ca[k] / n) * (cb[k] / n) for k in set(ca) | set(cb))
    if pe >= 1.0:
        return 1.0 if agree == 1.0 else 0.0
    return (agree - pe) / (1 - pe)


def krippendorff_alpha_nominal(units):
    """units: list of label lists (per unit, annotators present). Returns alpha or None."""
    pairable = [u for u in units if len(u) >= 2]
    if not pairable:
        return None
    n = sum(len(u) for u in pairable)
    values = Counter(v for u in pairable for v in u)
    pe = sum((c / n) * ((c - 1) / (n - 1)) for c in values.values()) if n > 1 else 1.0
    disagreements = total = 0
    for u in pairable:
        for i in range(len(u)):
            for j in range(i + 1, len(u)):
                total += 1
                disagreements += 0 if u[i] == u[j] else 1
    do = disagreements / total if total else 0.0
    if pe >= 1.0:
        return 1.0 if do == 0 else 0.0
    return 1 - do / (1 - pe)


def bpm_relation(a, b):
    """Classify a BPM pair: exact / near (<=2%) / half / double / other (log-ratio based)."""
    if a is None or b is None or a <= 0 or b <= 0:
        return 'missing'
    ratio = a / b
    if a == b:
        return 'exact'
    if abs(ratio - 2.0) <= 0.02 * 2.0:
        return 'double'
    if abs(ratio - 0.5) <= 0.02 * 0.5:
        return 'half'
    if abs(ratio - 1.0) <= 0.02:
        return 'near'
    return 'other'


def tonic_distance(a, b):
    if a not in PC or b not in PC:
        return None
    d = abs(PC[a] - PC[b]) % 12
    return min(d, 12 - d)


def key_confusion(a_tonic, a_mode, b_tonic, b_mode):
    if a_tonic not in PC or b_tonic not in PC:
        return 'unparsed'
    d = (PC[b_tonic] - PC[a_tonic]) % 12
    if d == 0 and a_mode == b_mode:
        return 'exact'
    if d == 0:
        return 'parallel'
    if d == 7 or d == 5:
        return 'fifth'
    if d in (3, 9) and {a_mode, b_mode} == {'major', 'minor'}:
        return 'relative'
    if d in (1, 11):
        return 'semitone'
    return 'other'


def agreement_report(records, corpus_by_id):
    """Full agreement analysis with insufficient-data guards (no fabricated statistics)."""
    valid, invalid = [], []
    for rec in records:
        problems = validate_record(rec, corpus_by_id)
        (invalid if problems else valid).append((rec, problems) if problems else rec)
    completed = [r for r in valid if r.get('status') == 'completed']
    by_track, duplicates = _pairs(completed)
    paired_tracks = {t: rs for t, rs in by_track.items() if len(rs) >= 2}
    report = {
        'records_total': len(records), 'valid_records': len(valid), 'invalid_records': len(invalid),
        'invalid_problems_sample': [p for _, probs in invalid[:5] for p in probs],
        'completed_records': len(completed), 'unique_tracks_annotated': len(by_track),
        'tracks_with_two_or_more_annotators': len(paired_tracks),
        'duplicate_submissions_detected': [f'{t}:{a}' for t, a in duplicates],
        'status': 'ok' if len(paired_tracks) >= MIN_PAIRED else 'insufficient_paired_annotations',
        'min_paired_required': MIN_PAIRED,
    }
    if len(paired_tracks) < MIN_PAIRED:
        report['agreement'] = None
        report['note'] = ('Fewer than %d tracks have two independent completed annotations; '
                          'agreement statistics would be misleading and are not reported.' % MIN_PAIRED)
        return report
    # First two annotators per track (deterministic order by annotator_id).
    pairs = []
    for track in sorted(paired_tracks):
        rs = sorted(paired_tracks[track], key=lambda r: r.get('annotator_id', ''))[:2]
        pairs.append(rs)
    n = len(pairs)
    bpm_counts = Counter(bpm_relation(a['bpm'].get('primary_bpm'), b['bpm'].get('primary_bpm'))
                         for a, b in pairs)
    conf_a = [a['bpm'].get('confidence') for a, b in pairs]
    conf_b = [b['bpm'].get('confidence') for a, b in pairs]
    mode_a = [a['key'].get('mode') for a, b in pairs]
    mode_b = [b['key'].get('mode') for a, b in pairs]
    tonic_a = [a['key'].get('tonic') for a, b in pairs]
    tonic_b = [b['key'].get('tonic') for a, b in pairs]
    dists = [tonic_distance(x, y) for x, y in zip(tonic_a, tonic_b)]
    report['agreement'] = {
        'n_paired_tracks': n,
        'bpm': {'relation_counts': dict(bpm_counts),
                'exact_rate': round(bpm_counts.get('exact', 0) / n, 4),
                'within_2pct_rate': round((bpm_counts.get('exact', 0) + bpm_counts.get('near', 0)) / n, 4),
                'confidence_exact_rate': round(sum(1 for x, y in zip(conf_a, conf_b) if x == y) / n, 4),
                'confidence_kappa': _kappa_or_none(conf_a, conf_b)},
        'key': {'tonic_exact_rate': round(sum(1 for x, y in zip(tonic_a, tonic_b) if x == y and x is not None) / n, 4),
                'tonic_distance_mean_semitones': round(sum(d for d in dists if d is not None) / max(1, sum(1 for d in dists if d is not None)), 4),
                'mode_kappa': _kappa_or_none(mode_a, mode_b),
                'exact_key_rate': round(sum(1 for a, b in pairs
                                             if (a['key'].get('tonic'), a['key'].get('mode')) == (b['key'].get('tonic'), b['key'].get('mode'))) / n, 4),
                'confusions': dict(Counter(key_confusion(a['key'].get('tonic'), a['key'].get('mode'),
                                                          b['key'].get('tonic'), b['key'].get('mode'))
                                     for a, b in pairs)),
                'ambiguity_agreement': round(sum(1 for a, b in pairs
                                                  if bool(a['key'].get('genuinely_ambiguous')) == bool(b['key'].get('genuinely_ambiguous'))) / n, 4)},
        'statistics_note': 'Cohen kappa for two-annotator categorical fields; Krippendorff alpha (nominal) '
                           'available for >2 annotators via krippendorff_alpha_nominal. Missing=excluded per-field.',
    }
    return report


def _kappa_or_none(a_labels, b_labels):
    pairs = [(x, y) for x, y in zip(a_labels, b_labels) if x is not None and y is not None]
    if len(pairs) < MIN_PAIRED:
        return None
    return round(cohen_kappa([x for x, _ in pairs], [y for _, y in pairs]), 4)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='+', required=True)
    ap.add_argument('--corpus-manifest', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    corpus = json.loads(pathlib.Path(args.corpus_manifest).read_text(encoding='utf-8'))
    by_id = {e['track_id']: e for e in corpus['entries']}
    records = []
    for path in args.annotations:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        records.extend(doc if isinstance(doc, list) else doc.get('annotations', []))
    report = agreement_report(records, by_id)
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"records={report['records_total']} valid={report['valid_records']} "
          f"paired_tracks={report['tracks_with_two_or_more_annotators']} status={report['status']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
