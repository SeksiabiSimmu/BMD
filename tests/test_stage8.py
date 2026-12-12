"""Stage 8 units: record validation, agreement statistics, benchmark guards, blindness literals."""
import json
import pathlib
import unittest

from support import tmpdir

import stage8_annotation_quality as q
import stage8_benchmark as bench

ROOT = pathlib.Path(__file__).resolve().parents[1]
CORPUS, BY_ID = bench.load_corpus_verified(ROOT)


def record(track_id, annotator='ann-A', bpm=128.0, tonic='C', mode='major', status='completed', **over):
    entry = BY_ID.get(track_id, {'sha256': '0' * 64, 'partition': 'dev'})
    rec = {
        'schema_version': 'stage8-annotation-v1', 'track_id': track_id,
        'audio_sha256': entry['sha256'], 'annotator_id': annotator,
        'session_id': annotator + '-s1', 'annotated_at': '2026-12-09T00:00:00Z',
        'original_partition': entry['partition'],
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': status,
        'bpm': {'primary_bpm': bpm, 'alternative_bpm': None, 'alternative_relation': None,
                'stability': 'stable', 'tempo_changes': False, 'confidence': 4, 'ambiguity_flag': False},
        'key': {'tonic': tonic, 'mode': mode, 'alternative': None, 'genuinely_ambiguous': False,
                'modulating': False, 'stability': 'stable', 'confidence': 4},
        'flags': [],
    }
    rec.update(over)
    return rec


def sample_track():
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    return sampling['entries'][0]['track_id']


class ValidationTests(unittest.TestCase):
    def test_valid_record_passes(self):
        self.assertEqual(q.validate_record(record(sample_track()), BY_ID), [])

    def test_wrong_checksum_rejected(self):
        bad = record(sample_track(), audio_sha256='0' * 64)
        self.assertTrue(any('sha256' in p for p in q.validate_record(bad, BY_ID)))

    def test_confirmation_track_rejected(self):
        conf = next(e for e in CORPUS['entries'] if e['partition'] == 'confirmation')
        rec = record(conf['track_id'])
        self.assertTrue(any('partition' in p for p in q.validate_record(rec, BY_ID)))

    def test_detector_seen_rejected(self):
        rec = record(sample_track())
        rec['prior_knowledge']['saw_detector_predictions'] = True
        self.assertTrue(any('detector' in p for p in q.validate_record(rec, BY_ID)))

    def test_completed_requires_listening_and_bpm(self):
        rec = record(sample_track(), bpm=None)
        self.assertTrue(q.validate_record(rec, BY_ID))

    def test_unknown_track_rejected(self):
        rec = record('no-such-track')
        self.assertTrue(q.validate_record(rec, BY_ID))


class AgreementTests(unittest.TestCase):
    def _pair(self, bpm_b=128.0, tonic_b='C', mode_b='major'):
        tid = sample_track()
        a = record(tid, 'ann-A')
        b = record(tid, 'ann-B', bpm=bpm_b, tonic=tonic_b, mode=mode_b)
        return a, b

    def test_bpm_relation_classes(self):
        self.assertEqual(q.bpm_relation(128, 128), 'exact')
        self.assertEqual(q.bpm_relation(128, 130), 'near')
        self.assertEqual(q.bpm_relation(128, 64), 'double')
        self.assertEqual(q.bpm_relation(64, 128), 'half')
        self.assertEqual(q.bpm_relation(128, 90), 'other')

    def test_insufficient_pairs_refuse_statistics(self):
        a, b = self._pair()
        report = q.agreement_report([a, b], BY_ID)
        self.assertEqual(report['status'], 'insufficient_paired_annotations')
        self.assertIsNone(report['agreement'])

    def test_agreement_computes_with_enough_pairs(self):
        records = []
        sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
        for e in sampling['entries'][:12]:
            records.append(record(e['track_id'], 'ann-A'))
            records.append(record(e['track_id'], 'ann-B', bpm=64.0, tonic='A', mode='minor'))
        report = q.agreement_report(records, BY_ID)
        self.assertEqual(report['status'], 'ok')
        ag = report['agreement']
        self.assertEqual(ag['bpm']['relation_counts'].get('double'), 12)
        self.assertEqual(ag['key']['exact_key_rate'], 0.0)
        self.assertIn('relative', ag['key']['confusions'])


class BenchmarkGuardTests(unittest.TestCase):
    def test_sampling_manifest_has_no_confirmation_tracks(self):
        doc = bench.load_sampling(ROOT)
        conf = set(json.loads((ROOT / 'evaluations/stage7-partition-manifest.json').read_text(encoding='utf-8'))['partitions']['confirmation'])
        self.assertFalse({e['track_id'] for e in doc['entries']} & conf)

    def test_tool_source_has_no_reference_labels(self):
        html = (ROOT / 'tests/stage8_annotate.html').read_text(encoding='utf-8')
        for forbidden in ('keys_txt', 'store_meta', 'key_labels', 'bpm_labels'):
            self.assertNotIn(forbidden, html, forbidden)

    def test_zero_annotations_reports_pending(self):
        result = bench.evaluate_human([])
        self.assertEqual(result['status'], 'pending_human_annotations')
        self.assertEqual(result['human_labelled_tracks'], 0)


class Stage9AgreementTests(unittest.TestCase):
    def test_bpm_bands_distinguish_octave_from_tolerance(self):
        import stage9_agreement as s9
        self.assertEqual(s9.bpm_band(128, 128), 'exact')
        self.assertEqual(s9.bpm_band(128, 129), 'within_1bpm')
        self.assertEqual(s9.bpm_band(128, 130), 'within_2pct')
        self.assertEqual(s9.bpm_band(128, 133), 'within_5pct')
        self.assertEqual(s9.bpm_band(128, 64), 'double')   # first value is double the second
        self.assertEqual(s9.bpm_band(64, 128), 'half')
        self.assertEqual(s9.bpm_band(128, 90), 'other')
        self.assertEqual(s9.bpm_band(None, 128), 'missing')

    def test_fleiss_perfect_and_chance(self):
        import stage9_agreement as s9
        self.assertEqual(s9.fleiss_kappa([['major', 'major'], ['minor', 'minor']]), 1.0)
        self.assertLess(s9.fleiss_kappa([['major', 'minor'], ['major', 'minor']]), 1.0)

    def test_v2_insufficient_guard_and_bands(self):
        import stage9_agreement as s9
        sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
        few = [record(sampling['entries'][0]['track_id'], 'ann-A'),
               record(sampling['entries'][0]['track_id'], 'ann-B')]
        report = s9.agreement_report_v2(few, BY_ID)
        self.assertEqual(report['status'], 'insufficient_paired_annotations')
        self.assertIsNone(report['agreement_v2'])
        records = []
        for e in sampling['entries'][:12]:
            records.append(record(e['track_id'], 'ann-A'))
            records.append(record(e['track_id'], 'ann-B', bpm=64.0))
        report = s9.agreement_report_v2(records, BY_ID)
        self.assertEqual(report['status'], 'ok')
        self.assertEqual(report['agreement_v2']['bpm_bands'].get('double'), 12)


if __name__ == '__main__':
    unittest.main()
