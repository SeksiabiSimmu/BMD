"""Phase 15 WP2: dataset characterization from the Stage 7/8 manifests.

Store labels here are sampling strata only — they are NOT ground truth and
must never be scored against as if human-verified. This report exists so the
human campaign's coverage (and its known thin cells) is machine-readable:
genre counts, store-BPM distribution, mode-family counts, duration stats,
and the modal-flavour scarcity, all derived from the pinned manifests.
Output: evaluations/annotation_campaign/reports/dataset-characterization.json
"""
import argparse
import json
import pathlib
import statistics
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODAL_WORDS = ('dorian', 'phrygian', 'lydian', 'mixolydian', 'locrian')


def _mode_family(store_key):
    if not store_key:
        return 'none'
    text = str(store_key).lower()
    if any(w in text for w in MODAL_WORDS):
        return 'modal-flavour'
    if 'min' in text:
        return 'minor'
    if 'maj' in text:
        return 'major'
    return 'other'


def characterize(sampling_entries, corpus_by_id):
    rows = []
    for e in sampling_entries:
        c = corpus_by_id[e['track_id']]
        labels = c.get('bpm_labels') or {}
        keys = c.get('key_labels') or {}
        flavour_text = ' '.join(str(v) for v in keys.values()).lower()
        rows.append({
            'track_id': e['track_id'],
            'genre': e.get('genre') or c.get('genre'),
            'partition': e.get('original_partition'),
            'batch': e.get('batch'),
            'duration_s': e.get('duration_s') or c.get('duration_s'),
            'store_bpm': labels.get('store_meta'),
            'store_key': keys.get('store_meta'),
            'analyst_key': keys.get('keys_txt'),
            'modal_flavour': any(w in flavour_text for w in MODAL_WORDS),
        })
    bpms = sorted(r['store_bpm'] for r in rows
                  if isinstance(r['store_bpm'], (int, float)) and r['store_bpm'] > 0)
    bands = Counter()
    for b in bpms:
        if b < 90:
            bands['<90'] += 1
        elif b < 120:
            bands['90-119'] += 1
        elif b < 140:
            bands['120-139'] += 1
        elif b < 175:
            bands['140-174'] += 1
        else:
            bands['>=175'] += 1
    durations = sorted(r['duration_s'] for r in rows if isinstance(r['duration_s'], (int, float)))
    return {
        'n_tracks': len(rows),
        'human_annotations': 0,
        'status': 'awaiting_human_annotators',
        'genres': dict(Counter(r['genre'] for r in rows)),
        'partitions': dict(Counter(r['partition'] for r in rows)),
        'batches': dict(Counter(r['batch'] for r in rows)),
        'store_bpm': {
            'labelled': len(bpms),
            'unlabelled_or_zero': len(rows) - len(bpms),
            'min': bpms[0] if bpms else None,
            'median': statistics.median(bpms) if bpms else None,
            'max': bpms[-1] if bpms else None,
            'bands': dict(bands),
        },
        'store_key_families': dict(Counter(_mode_family(r['store_key']) for r in rows)),
        'analyst_key_families': dict(Counter(_mode_family(r['analyst_key']) for r in rows)),
        'modal_flavour_tracks': sum(1 for r in rows if r['modal_flavour']),
        'duration_s': {
            'total_hours': round(sum(durations) / 3600, 2) if durations else None,
            'median': statistics.median(durations) if durations else None,
            'max': durations[-1] if durations else None,
        },
        'provenance': {
            'corpus': 'Stage 7 corpus (Beatport-sourced store metadata strata; see stage7-corpus-manifest.json)',
            'audio_location': 'Persistent sibling annotation_campaign/audio/ (hash-verified, NOT in git); do not redistribute copyrighted audio',
            'selection': 'stage8-sampling-manifest.json (seed 20261209, dev+validation pool of 539; confirmation excluded by construction)',
            'labels_note': 'store/analyst labels in manifests are sampling strata, NOT human ground truth',
        },
        'known_limitations': [
            'Genre cells 6-17 tracks: no genre-level accuracy claims.',
            'Modal-flavour tracks are scarce by source labels (see modal_flavour_tracks).',
            'Store-BPM strata describe catalogue convention, not perceived tempo.',
        ],
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--sampling', default=str(ROOT / 'evaluations/stage8-sampling-manifest.json'))
    ap.add_argument('--corpus', default=str(ROOT / 'evaluations/stage7-corpus-manifest.json'))
    ap.add_argument('--out', default=str(ROOT / 'evaluations/annotation_campaign/reports/dataset-characterization.json'))
    args = ap.parse_args(argv)
    sampling = json.loads(pathlib.Path(args.sampling).read_text(encoding='utf-8'))
    corpus = json.loads(pathlib.Path(args.corpus).read_text(encoding='utf-8'))
    by_id = {e['track_id']: e for e in corpus['entries']}
    report = characterize(sampling['entries'], by_id)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"n={report['n_tracks']} genres={len(report['genres'])} modal_flavour={report['modal_flavour_tracks']} "
          f"store_bpm_median={report['store_bpm']['median']} -> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
