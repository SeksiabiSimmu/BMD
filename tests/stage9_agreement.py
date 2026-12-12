"""Stage 9 agreement analytics: BPM tolerance bands, Fleiss kappa, bootstrap CIs.

Extends tests/stage8_annotation_quality.py (validation, Cohen kappa, Krippendorff
alpha, insufficient-data guards are reused from there). Every statistic is
reported with its eligible paired count; below 10 paired tracks the report is
an explicit insufficient-data status with no numbers.
"""
import argparse
import json
import pathlib
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stage8_annotation_quality as q  # noqa: E402

MIN_PAIRED = q.MIN_PAIRED


def bpm_band(a, b):
    """Nested tolerance classification of a BPM pair (log-ratio friendly)."""
    if a is None or b is None or a <= 0 or b <= 0:
        return 'missing'
    if a == b:
        return 'exact'
    ratio = a / b
    if abs(ratio - 2.0) <= 0.04:
        return 'double'
    if abs(ratio - 0.5) <= 0.01:
        return 'half'
    if abs(a - b) <= 1.0:
        return 'within_1bpm'
    if abs(ratio - 1.0) <= 0.02:
        return 'within_2pct'
    if abs(ratio - 1.0) <= 0.05:
        return 'within_5pct'
    return 'other'


def fleiss_kappa(units):
    """Fleiss' kappa for nominal categories across >=2 raters per unit."""
    units = [u for u in units if len(u) >= 2]
    if not units:
        return None
    cats = sorted({v for u in units for v in u})
    n_raters = max(len(u) for u in units)
    po_total = 0.0
    for u in units:
        counts = Counter(u)
        n = len(u)
        po_total += sum(c * (c - 1) for c in counts.values()) / (n * (n - 1))
    po = po_total / len(units)
    marginals = Counter(v for u in units for v in u)
    total = sum(marginals.values())
    pe = sum((c / total) ** 2 for c in marginals.values())
    if pe >= 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def _bootstrap(values, reps=1000, seed=20261209):
    if not values:
        return [None, None]
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return [round(means[int(0.025 * reps)], 4), round(means[int(0.975 * reps)], 4)]


def agreement_report_v2(records, corpus_by_id):
    base = q.agreement_report(records, corpus_by_id)
    report = dict(base)
    if base['status'] != 'ok':
        report['agreement_v2'] = None
        return report
    by_track, _ = q._pairs([r for r in records if r.get('status') == 'completed'])
    paired = {t: rs for t, rs in by_track.items() if len(rs) >= 2}
    tracks = sorted(paired)
    # Per-track first-two-annotator pairs (deterministic order) for band counts.
    first_two = [sorted(paired[t], key=lambda r: r.get('annotator_id', ''))[:2] for t in tracks]
    bands = Counter(bpm_band(a['bpm'].get('primary_bpm'), b['bpm'].get('primary_bpm')) for a, b in first_two)
    n = len(first_two)
    closeness = [1.0 if bpm_band(a['bpm'].get('primary_bpm'), b['bpm'].get('primary_bpm'))
                 in ('exact', 'within_1bpm', 'within_2pct') else 0.0 for a, b in first_two]
    modal_units = []
    for t in tracks:
        labels = [r['key'].get('mode') for r in paired[t]
                  if r['key'].get('mode') in ('dorian', 'phrygian', 'lydian', 'mixolydian', 'aeolian', 'locrian')]
        if labels:
            modal_units.append(labels)
    report['agreement_v2'] = {
        'n_paired_tracks': n,
        'bpm_bands': dict(bands),
        'bpm_within_2pct_rate': round(sum(closeness) / n, 4) if n else 0,
        'bpm_within_5pct_rate': round(sum(1 for a, b in first_two
                                          if bpm_band(a['bpm'].get('primary_bpm'), b['bpm'].get('primary_bpm'))
                                          in ('exact', 'within_1bpm', 'within_2pct', 'within_5pct')) / n, 4) if n else 0,
        'bpm_within_2pct_ci': _bootstrap(closeness),
        'tempo_stability_agreement': round(sum(1 for a, b in first_two
                                                if a['bpm'].get('stability') == b['bpm'].get('stability')) / n, 4),
        'tempo_change_agreement': round(sum(1 for a, b in first_two
                                            if bool(a['bpm'].get('tempo_changes')) == bool(b['bpm'].get('tempo_changes'))) / n, 4),
        'mode_fleiss_kappa': (round(fleiss_kappa([[r['key'].get('mode') for r in paired[t]] for t in tracks]), 4)
                              if tracks else None),
        'modal_family_tracks': len(modal_units),
        'modulation_agreement': round(sum(1 for a, b in first_two
                                          if bool(a['key'].get('modulating')) == bool(b['key'].get('modulating'))) / n, 4),
        'note': 'Bootstrap CIs resample tracks (paired). Statistics suppressed below 10 paired tracks by the Stage 8 guard.',
    }
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='*', default=[])
    ap.add_argument('--corpus-manifest', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    corpus = json.loads(pathlib.Path(args.corpus_manifest).read_text(encoding='utf-8'))
    by_id = {e['track_id']: e for e in corpus['entries']}
    records = []
    for path in args.annotations:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        records.extend(doc if isinstance(doc, list) else doc.get('annotations', []))
    report = agreement_report_v2(records, by_id)
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"records={report['records_total']} paired={report['tracks_with_two_or_more_annotators']} "
          f"status={report['status']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
