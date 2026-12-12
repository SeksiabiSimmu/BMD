"""Stage 9 units: validation strengthening, adjudication, human evaluation, closeout.

All fixtures are synthetic records built in-memory (tooling tests only);
nothing here is, or counts as, a human annotation.
"""
import json
import pathlib
import unittest

import stage8_annotation_quality as q
import stage8_benchmark as bench
import stage9_adjudication as adjmod
import stage9_closeout as closeout
import stage9_human_evaluation as hev

ROOT = pathlib.Path(__file__).resolve().parents[1]
CORPUS, BY_ID = bench.load_corpus_verified(ROOT)
SAMPLING = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
SAMPLING_BY_ID = {e['track_id']: e for e in SAMPLING['entries']}
TRACKS = [e['track_id'] for e in SAMPLING['entries'][:14]]


def record(track_id, annotator='ann-A', bpm=128.0, store=None, tonic='C', mode='major', **bpm_over):
    entry = BY_ID[track_id]
    rec = {
        'schema_version': 'stage8-annotation-v1', 'track_id': track_id,
        'audio_sha256': entry['sha256'], 'annotator_id': annotator,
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
    rec['bpm'].update(bpm_over)
    return rec


def adjudication(track_id, refs=('ann-A', 'ann-B'), final_bpm=128.0, final_key='C major',
                 consensus=True, reasoning='listened to both, kick pattern decides', **over):
    adj = {'track_id': track_id, 'adjudicator_id': 'adj-1', 'adjudicated_at': '2026-12-10T01:00:00Z',
           'original_annotation_ids': list(refs), 'final_bpm': final_bpm, 'final_key': final_key,
           'consensus': consensus, 'unresolved': False, 'confidence': 4, 'reasoning': reasoning}
    adj.update(over)
    return adj


class ValidationStrengtheningTests(unittest.TestCase):
    def test_store_bpm_out_of_range_rejected(self):
        self.assertTrue(q.validate_record(record(TRACKS[0], store=999), BY_ID))

    def test_valid_store_bpm_passes(self):
        self.assertEqual(q.validate_record(record(TRACKS[0], store=256.0), BY_ID), [])

    def test_saw_reference_labels_rejected(self):
        rec = record(TRACKS[0])
        rec['prior_knowledge']['saw_reference_labels'] = True
        self.assertTrue(any('reference' in p for p in q.validate_record(rec, BY_ID)))

    def test_confidence_range_enforced(self):
        self.assertTrue(q.validate_record(record(TRACKS[0], confidence=9), BY_ID))

    def test_missing_timestamp_rejected_for_completed(self):
        rec = record(TRACKS[0])
        del rec['annotated_at']
        self.assertTrue(any('annotated_at' in p for p in q.validate_record(rec, BY_ID)))


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        self.records = [record(TRACKS[0], 'ann-A'), record(TRACKS[0], 'ann-B', bpm=64.0)]
        self.originals = adjmod.originals_by_track(self.records)

    def test_valid_adjudication_passes_and_originals_preserved(self):
        adj = adjudication(TRACKS[0])
        self.assertEqual(adjmod.validate_adjudication(adj, self.originals), [])
        summary = adjmod.summarize([adj], self.records)
        self.assertEqual(summary['adjudicated_tracks'], 1)
        self.assertEqual(summary['originals_preserved_tracks'], 1)
        self.assertEqual(self.records[1]['bpm']['primary_bpm'], 64.0)  # untouched

    def test_unknown_original_reference_rejected(self):
        adj = adjudication(TRACKS[0], refs=('ann-A', 'ann-Z'))
        self.assertTrue(adjmod.validate_adjudication(adj, self.originals))

    def test_unresolved_cannot_claim_consensus_or_final_bpm(self):
        adj = adjudication(TRACKS[0], consensus=True, unresolved=True)
        self.assertTrue(adjmod.validate_adjudication(adj, self.originals))
        adj2 = adjudication(TRACKS[0], consensus=False, unresolved=True, final_bpm=128.0)
        self.assertTrue(adjmod.validate_adjudication(adj2, self.originals))

    def test_reasoning_required(self):
        adj = adjudication(TRACKS[0], reasoning='  ')
        self.assertTrue(adjmod.validate_adjudication(adj, self.originals))

    def test_summary_pending_with_no_adjudications(self):
        self.assertEqual(adjmod.summarize([], [])['status'], 'pending_human_annotations')


class HumanEvaluationTests(unittest.TestCase):
    def test_pending_guard_with_no_records(self):
        rep = hev.evaluate([], [])
        self.assertEqual(rep['status'], 'pending_human_annotations')
        self.assertEqual(rep['human_labelled_tracks'], 0)

    def test_perceived_and_store_targets_are_separate(self):
        recs, rows = [], []
        for i, tid in enumerate(TRACKS[:10]):
            recs.append(record(tid, 'ann-A', bpm=128.0, store=256.0))
            rows.append({'track_id': tid, 'genre': SAMPLING_BY_ID[tid]['genre'],
                         'bpm': {'bpm': 128.0}, 'key_SHIP': 'C'})
        rep = hev.evaluate(rows, recs, sampling_by_id=SAMPLING_BY_ID)
        self.assertEqual(rep['status'], 'evaluated')
        self.assertEqual(rep['bpm_perceived']['exact_rate'], 1.0)
        self.assertEqual(rep['bpm_store_convention']['exact_rate'], 0.0)
        self.assertEqual(rep['bpm_store_convention']['half_time_error_rate'], 1.0)  # pred 128 = half of store GT 256
        self.assertEqual(rep['key']['exact_rate_of_gt'], 1.0)

    def test_half_double_split_not_folded(self):
        recs = [record(TRACKS[0], 'ann-A', bpm=128.0), record(TRACKS[0], 'ann-B', bpm=64.0)]
        gt, stats = hev.resolve_gt(recs)
        self.assertIsNone(gt[TRACKS[0]]['perceived_bpm'])
        self.assertEqual(stats['ambiguous_split_bpm'], 1)

    def test_adjudication_wins_for_perceived(self):
        recs = [record(TRACKS[0], 'ann-A', bpm=128.0), record(TRACKS[0], 'ann-B', bpm=64.0)]
        gt, _ = hev.resolve_gt(recs, [adjudication(TRACKS[0], final_bpm=130.0)])
        self.assertEqual(gt[TRACKS[0]]['perceived_bpm'], 130.0)
        self.assertEqual(gt[TRACKS[0]]['source'], 'adjudicated')

    def test_key_parsing_shapes(self):
        self.assertEqual(hev.parse_key('Am'), ('A', 'minor'))
        self.assertEqual(hev.parse_key('F#'), ('F#', 'major'))
        self.assertEqual(hev.parse_key({'key': 'Db min'}), ('C#', 'minor'))
        self.assertIsNone(hev.parse_key(None))
        self.assertIsNone(hev.parse_key('cannot-determine'))

    def test_refusal_counts_as_unanswered_not_wrong(self):
        recs = [record(TRACKS[0], 'ann-A', bpm=128.0)]
        rows = [{'track_id': TRACKS[0], 'bpm': {'bpm': None}, 'key_SHIP': None}]
        rep = hev.evaluate(rows, recs, sampling_by_id=SAMPLING_BY_ID)
        self.assertEqual(rep['bpm_perceived']['n_answered'], 0)
        self.assertEqual(rep['bpm_perceived']['coverage'], 0.0)
        self.assertEqual(rep['key']['coverage'], 0.0)


class CloseoutTests(unittest.TestCase):
    def test_progress_zero_state(self):
        prog = closeout.build_progress(SAMPLING, [], [])
        self.assertEqual(prog['unique_tracks_selected'], 200)
        self.assertEqual(prog['unique_tracks_annotated'], 0)
        self.assertEqual(prog['unresolved'], 200)
        self.assertEqual(prog['status'], 'awaiting_human_annotators')

    def test_audio_filename_derivation_matches_corpus(self):
        # HTML falls back to '<track_id>.mp3'; pin it against the corpus manifest.
        for e in SAMPLING['entries']:
            self.assertEqual(e['track_id'] + '.mp3', BY_ID[e['track_id']]['file'])

    def test_html_has_store_field_and_adjudication_confidence(self):
        html = (ROOT / 'tests/stage8_annotate.html').read_text(encoding='utf-8')
        self.assertIn('id="bpm_store"', html)
        self.assertIn('store_convention_bpm', html)
        self.assertIn('id="adj_unresolved"', html)
        self.assertIn('currentList().length', html)  # step() bound fix


if __name__ == '__main__':
    unittest.main()
