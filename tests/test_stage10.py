"""Stage 10 units: calibration gate, ingest/backup, guideline version, progress, E2E dry-run.

All records here are synthetic TOOLING FIXTURES built in-memory or in tmp dirs.
They prove the machinery; they are not, and never count as, human annotations.
"""
import json
import pathlib
import tempfile
import unittest

import stage8_annotation_quality as q
import stage8_benchmark as bench
import stage9_closeout as closeout
import stage10_calibration as calib
import stage10_ingest as ingest
import stage9_human_evaluation as hev
import stage9_agreement as agr2

ROOT = pathlib.Path(__file__).resolve().parents[1]
CORPUS, BY_ID = bench.load_corpus_verified(ROOT)
SAMPLING = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
SAMPLING_BY_ID = {e['track_id']: e for e in SAMPLING['entries']}
TRACKS = [e['track_id'] for e in SAMPLING['entries'][:14]]
CALIB = SAMPLING['calibration']


def record(track_id, annotator='ann-A', bpm=128.0, store=None, tonic='C', mode='major', **kw):
    entry = BY_ID.get(track_id, {'sha256': '0' * 64, 'partition': 'dev'})
    rec = {
        'schema_version': 'stage8-annotation-v1', 'guideline_version': 'bmd-annotation-guidelines-v2',
        'track_id': track_id, 'audio_sha256': entry['sha256'], 'annotator_id': annotator,
        'session_id': annotator + '-s1', 'annotated_at': '2026-12-10T00:00:00Z',
        'original_partition': entry['partition'],
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': 'completed',
        'bpm': {'primary_bpm': bpm, 'alternative_bpm': None, 'store_convention_bpm': store,
                'alternative_relation': None, 'stability': 'stable', 'tempo_changes': False,
                'confidence': 4, 'ambiguity_flag': False},
        'key': {'tonic': tonic, 'mode': mode, 'alternative': None, 'genuinely_ambiguous': False,
                'modulating': False, 'stability': 'stable', 'confidence': 4},
        'flags': [],
    }
    rec.update(kw)
    return rec


def calib_record(entry, annotator='ann-A', bpm=None, tonic=None, mode=None):
    ans = entry['known_answers']
    gt = hev.parse_key(ans['gt_keys'][0])
    return {
        'schema_version': 'stage8-annotation-v1', 'track_id': entry['track_id'],
        'audio_sha256': '', 'annotator_id': annotator, 'session_id': annotator + '-cal',
        'annotated_at': '2026-12-10T00:00:00Z', 'original_partition': 'dev',
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': 'completed',
        'bpm': {'primary_bpm': ans['bpm'] if bpm is None else bpm, 'confidence': 4, 'ambiguity_flag': False},
        'key': {'tonic': gt[0] if tonic is None else tonic, 'mode': gt[1] if mode is None else mode,
                'confidence': 4},
        'flags': [],
    }


class CalibrationGateTests(unittest.TestCase):
    def test_perfect_calibration_passes(self):
        recs = [calib_record(c) for c in CALIB]
        rep = calib.score_records(recs, CALIB)
        self.assertEqual(rep['ann-A']['status'], 'PASS')
        self.assertEqual(rep['ann-A']['bpm_within_2pct'], 12)

    def test_wrong_tempo_fails_gate(self):
        recs = [calib_record(c, bpm=64.0) for c in CALIB]
        rep = calib.score_records(recs, CALIB)
        self.assertEqual(rep['ann-A']['status'], 'FAIL')
        self.assertEqual(rep['ann-A']['bpm_within_2pct'], 0)

    def test_main_batch_records_do_not_pollute_calibration(self):
        recs = [calib_record(c) for c in CALIB] + [record(TRACKS[0])]
        rep = calib.score_records(recs, CALIB)
        self.assertEqual(rep['ann-A']['completed'], 12)


class GuidelineVersionTests(unittest.TestCase):
    def test_guideline_version_accepted(self):
        self.assertEqual(q.validate_record(record(TRACKS[0]), BY_ID), [])

    def test_empty_guideline_version_rejected(self):
        rec = record(TRACKS[0], guideline_version='  ')
        self.assertTrue(any('guideline_version' in p for p in q.validate_record(rec, BY_ID)))

    def test_absent_guideline_version_still_valid(self):
        rec = record(TRACKS[0])
        del rec['guideline_version']
        self.assertEqual(q.validate_record(rec, BY_ID), [])

    def test_ui_stamps_guideline_version(self):
        html = (ROOT / 'tests/stage8_annotate.html').read_text(encoding='utf-8')
        self.assertIn('bmd-annotation-guidelines-v2', html)
        self.assertIn('guideline_version: GUIDELINE_VERSION', html)
        self.assertIn('guidelines §12', html)


class IngestTests(unittest.TestCase):
    def test_backup_dedupe_and_preservation(self):
        calib_ids = {c['track_id'] for c in CALIB}
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            src = td / 'stage8-annotations-ann-A.json'
            src.write_text(json.dumps([record(TRACKS[0]), record(TRACKS[1])]), encoding='utf-8')
            inbox = td / 'inbox'
            e1, o1 = ingest.ingest_file(src, inbox, BY_ID, SAMPLING_BY_ID, calib_ids)
            self.assertEqual(o1, 'imported')
            self.assertEqual(e1['valid_records'], 2)
            backup = inbox / e1['backup_file']
            self.assertTrue(backup.exists())
            # mutate the source: backup must be untouched, re-ingest must dedupe by new hash only
            src.write_text(json.dumps([record(TRACKS[0])]), encoding='utf-8')
            e2, o2 = ingest.ingest_file(src, inbox, BY_ID, SAMPLING_BY_ID, calib_ids)
            self.assertEqual(o2, 'imported')
            manifest = json.loads((inbox / 'ingest-manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(len(manifest['entries']), 2)
            # re-ingest the unchanged second file -> duplicate, manifest unchanged
            _, o3 = ingest.ingest_file(src, inbox, BY_ID, SAMPLING_BY_ID, calib_ids)
            self.assertEqual(o3, 'duplicate_backup')
            manifest = json.loads((inbox / 'ingest-manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(len(manifest['entries']), 2)
            self.assertEqual(len(json.loads(backup.read_text(encoding='utf-8'))), 2)

    def test_invalid_records_counted_not_dropped(self):
        with tempfile.TemporaryDirectory() as td:
            td = pathlib.Path(td)
            bad = record(TRACKS[0])
            bad['bpm']['primary_bpm'] = 9999
            src = td / 'bad.json'
            src.write_text(json.dumps([bad]), encoding='utf-8')
            entry, _ = ingest.ingest_file(src, td / 'inbox', BY_ID, SAMPLING_BY_ID, set())
            self.assertEqual(entry['invalid_records'], 1)
            self.assertEqual(entry['valid_records'], 0)


class ProgressAndE2ETests(unittest.TestCase):
    def test_progress_categories_with_disagreement(self):
        recs = []
        for tid in TRACKS[:12]:
            recs.append(record(tid, 'ann-A', bpm=128.0))
            recs.append(record(tid, 'ann-B', bpm=64.0))  # half-time split on every track
        prog = closeout.build_progress(SAMPLING, recs, [])
        self.assertEqual(prog['tracks_with_two_or_more_annotators'], 12)
        self.assertEqual(prog['tracks_requiring_adjudication'], 12)
        self.assertEqual(prog['tracks_fully_adjudicated'], 0)

    def test_e2e_agreement_adjudication_evaluation(self):
        recs, adjs = [], []
        for tid in TRACKS[:12]:
            recs.append(record(tid, 'ann-A', bpm=128.0, store=128.0))
            recs.append(record(tid, 'ann-B', bpm=64.0, store=128.0))
            adjs.append({'track_id': tid, 'adjudicator_id': 'adj-1',
                         'adjudicated_at': '2026-12-10T02:00:00Z',
                         'original_annotation_ids': ['ann-A', 'ann-B'],
                         'final_bpm': 128.0, 'final_key': 'C major', 'consensus': True,
                         'unresolved': False, 'confidence': 4,
                         'reasoning': 'synthetic fixture: kick pattern decides metre'})
        prog = closeout.build_progress(SAMPLING, recs, adjs)
        self.assertEqual(prog['tracks_fully_adjudicated'], 12)
        self.assertEqual(prog['tracks_requiring_adjudication'], 0)
        rep = agr2.agreement_report_v2(recs, BY_ID)
        self.assertEqual(rep['status'], 'ok')
        self.assertEqual(rep['agreement_v2']['bpm_bands'].get('double'), 12)
        rows = [{'track_id': t, 'bpm': {'bpm': 128.0}, 'key_SHIP': 'C'} for t in TRACKS[:12]]
        ev = hev.evaluate(rows, recs, adjs, sampling_by_id=SAMPLING_BY_ID)
        self.assertEqual(ev['status'], 'evaluated')
        self.assertEqual(ev['bpm_perceived']['exact_rate'], 1.0)   # adjudicated perceived = 128
        self.assertEqual(ev['bpm_store_convention']['exact_rate'], 1.0)
        self.assertEqual(ev['key']['exact_rate_of_gt'], 1.0)


if __name__ == '__main__':
    unittest.main()
