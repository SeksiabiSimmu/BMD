"""Phase 22 WP2: end-to-end annotation workflow dry run on SYNTHETIC data.

Everything runs in %TEMP%/bmd-phase22-dryrun/ with pseudonyms dryrun-A/B/C.
The script asserts at the end that the real campaign state is byte-identical
(no inbox created, progress file unchanged) — synthetic submissions can never
masquerade as human progress. Output: evaluations/phase22/annotation-workflow-validation.json
"""
import hashlib
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import stage10_calibration as calib  # noqa: E402
import stage10_ingest as ingest  # noqa: E402
import stage8_benchmark as bench  # noqa: E402
import stage8_annotation_quality as q  # noqa: E402
import stage9_closeout as closeout  # noqa: E402
import stage9_agreement as agr2  # noqa: E402
import stage9_human_evaluation as hev  # noqa: E402

WORK = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase22-dryrun'
INBOX = WORK / 'inbox'
SYNTH = 'SYNTHETIC-DRYRUN'


def calib_attempt(annotator, entry, bpm_delta=0.0):
    ans = entry['known_answers']
    gt = hev.parse_key(ans['gt_keys'][0])
    return {
        'schema_version': 'stage8-annotation-v1', 'guideline_version': SYNTH,
        'track_id': entry['track_id'], 'audio_sha256': '', 'annotator_id': annotator,
        'session_id': annotator + '-cal', 'annotated_at': '2026-12-12T00:00:00Z',
        'original_partition': 'dev',
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': 'completed',
        'bpm': {'primary_bpm': ans['bpm'] + bpm_delta, 'confidence': 4, 'ambiguity_flag': False},
        'key': {'tonic': gt[0], 'mode': gt[1], 'confidence': 4},
        'flags': [SYNTH],
    }


def main_record(entry, corpus_entry, annotator, bpm, tonic, mode):
    return {
        'schema_version': 'stage8-annotation-v1', 'guideline_version': SYNTH,
        'track_id': entry['track_id'], 'audio_sha256': corpus_entry['sha256'],
        'annotator_id': annotator, 'session_id': annotator + '-s1',
        'annotated_at': '2026-12-12T01:00:00Z', 'original_partition': corpus_entry['partition'],
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': 'completed',
        'bpm': {'primary_bpm': bpm, 'alternative_bpm': None, 'store_convention_bpm': bpm,
                'alternative_relation': None, 'stability': 'stable', 'tempo_changes': False,
                'confidence': 4, 'ambiguity_flag': False},
        'key': {'tonic': tonic, 'mode': mode, 'alternative': None, 'genuinely_ambiguous': False,
                'modulating': False, 'stability': 'stable', 'confidence': 4},
        'flags': [SYNTH],
    }


def main():
    progress_before = (ROOT / 'evaluations/stage9-annotation-progress.json').read_bytes()
    inbox_existed_before = (ROOT / 'evaluations/annotations-inbox').exists()
    WORK.mkdir(parents=True, exist_ok=True)
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    corpus, by_id = bench.load_corpus_verified(ROOT)
    calib_entries = sampling['calibration']
    steps = {}

    # 1. Calibration attempts: A pass x2; B fail -> retest pass x2 (3 attempts preserved)
    def attempt(annotator, delta=0.0):
        return [calib_attempt(annotator, e, delta) for e in calib_entries]
    attempts = {
        'dryrun-A': [attempt('dryrun-A'), attempt('dryrun-A')],
        'dryrun-B': [attempt('dryrun-B', delta=-70.0), attempt('dryrun-B'), attempt('dryrun-B')],
    }
    flat = [r for att in attempts.values() for a in att for r in a]
    scores = calib.score_attempts([a for att in attempts.values() for a in att], calib_entries, require_passes=2)
    # score_attempts groups by annotator across the flattened attempt list in order:
    steps['calibration'] = {
        ann: {'passes': s['passes'], 'qualified': s['qualified'],
              'attempt_statuses': [a['status'] for a in s['attempts']]}
        for ann, s in scores.items()
    }
    assert scores['dryrun-A']['qualified'] and scores['dryrun-B']['qualified'], steps['calibration']

    # 2. Pilot: first 10 batch-1 tracks, A/B independent; designed disagreements on 2
    pilot = [e for e in sampling['entries'] if e['batch'] == 'batch-1'][:10]
    recs_a, recs_b = [], []
    for i, e in enumerate(pilot):
        ce = by_id[e['track_id']]
        bpm = 120.0 + i
        recs_a.append(main_record(e, ce, 'dryrun-A', bpm, 'C', 'major'))
        if i == 0:      # half-time split disagreement
            recs_b.append(main_record(e, ce, 'dryrun-B', bpm / 2, 'C', 'major'))
        elif i == 1:    # key disagreement (relative)
            recs_b.append(main_record(e, ce, 'dryrun-B', bpm, 'A', 'minor'))
        else:
            recs_b.append(main_record(e, ce, 'dryrun-B', bpm, 'C', 'major'))
    for r in recs_a + recs_b:
        problems = q.validate_record(r, by_id)
        assert not problems, (r['track_id'], problems)
    steps['pilot_records_validated'] = len(recs_a) + len(recs_b)

    # 3. Ingest into TEMP inbox (never the repo inbox), dedupe on re-ingest
    sampling_by_id = {e['track_id']: e for e in sampling['entries']}
    calib_ids = {c['track_id'] for c in calib_entries}
    ingest_results = []
    for name, recs in (('dryrun-A-main.json', recs_a), ('dryrun-B-main.json', recs_b)):
        p = WORK / name
        p.write_text(json.dumps(recs), encoding='utf-8')
        entry, outcome = ingest.ingest_file(p, INBOX, by_id, sampling_by_id, calib_ids)
        entry2, outcome2 = ingest.ingest_file(p, INBOX, by_id, sampling_by_id, calib_ids)
        ingest_results.append({'file': name, 'outcome': outcome, 'reingest': outcome2,
                               'valid': entry['valid_records'], 'invalid': entry['invalid_records']})
    steps['ingest'] = ingest_results
    manifest = json.loads((INBOX / 'ingest-manifest.json').read_text(encoding='utf-8'))
    steps['inbox_manifest_entries'] = len(manifest['entries'])

    # 4. Agreement + adjudication (1 resolved, 1 unresolved)
    all_main = recs_a + recs_b
    agreement = agr2.agreement_report_v2(all_main, by_id)
    steps['agreement_status'] = agreement['status']
    steps['agreement_bpm_bands'] = agreement.get('agreement_v2', {}).get('bpm_bands')
    adjs = [
        {'track_id': pilot[0]['track_id'], 'adjudicator_id': 'dryrun-C',
         'adjudicated_at': '2026-12-12T02:00:00Z', 'guideline_version': SYNTH,
         'original_annotation_ids': ['dryrun-A', 'dryrun-B'], 'final_bpm': 120.0,
         'final_key': 'C major', 'consensus': True, 'unresolved': False, 'confidence': 4,
         'reasoning': 'SYNTHETIC dry-run adjudication: snare pattern decides metre.'},
        {'track_id': pilot[1]['track_id'], 'adjudicator_id': 'dryrun-C',
         'adjudicated_at': '2026-12-12T02:00:00Z', 'guideline_version': SYNTH,
         'original_annotation_ids': ['dryrun-A', 'dryrun-B'], 'final_bpm': None,
         'final_key': None, 'consensus': False, 'unresolved': True, 'confidence': 2,
         'reasoning': 'SYNTHETIC dry-run: relative major/minor genuinely undecidable here.'},
    ]
    prog = closeout.build_progress(sampling, all_main, adjs)
    steps['progress'] = {k: prog[k] for k in
                         ('tracks_with_two_or_more_annotators', 'tracks_requiring_adjudication',
                          'tracks_fully_adjudicated', 'adjudications_completed')}

    # 5. Synthetic detector evaluation (labelled synthetic; GT from dry-run records)
    det_rows = [{'track_id': e['track_id'], 'genre': e['genre'],
                 'bpm': {'bpm': 120.0 + i}, 'key_SHIP': 'C'}
                for i, e in enumerate(pilot)]
    ev = hev.evaluate(det_rows, all_main, adjs, sampling_by_id=sampling_by_id)
    steps['synthetic_evaluation'] = {'status': ev['status'],
                                     'perceived_exact_rate': ev.get('bpm_perceived', {}).get('exact_rate'),
                                     'key_exact_rate': ev.get('key', {}).get('exact_rate_of_gt')}

    # 6. Contamination guard: real campaign state untouched
    progress_after = (ROOT / 'evaluations/stage9-annotation-progress.json').read_bytes()
    inbox_after = (ROOT / 'evaluations/annotations-inbox').exists()
    steps['contamination_guard'] = {
        'progress_file_byte_identical': progress_before == progress_after,
        'repo_inbox_still_absent': inbox_after == inbox_existed_before,
        'synthetic_marker': SYNTH,
        'work_dir': str(WORK),
    }
    assert steps['contamination_guard']['progress_file_byte_identical']
    assert steps['contamination_guard']['repo_inbox_still_absent']

    doc = {
        'generated_by': 'scripts/phase22_dryrun.py',
        'label': 'SYNTHETIC DRY RUN — test data only, NOT human annotations or campaign progress',
        'steps': steps,
    }
    out = ROOT / 'evaluations/phase22/annotation-workflow-validation.json'
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(steps, indent=1)[:1800])
    print(f"-> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
