"""Stage 11 units: persistent workspace staging/integrity (synthetic audio in tmp).

Fixtures are tiny synthetic byte strings in temp dirs — tooling tests only,
never campaign audio and never human data.
"""
import hashlib
import json
import pathlib
import tempfile
import unittest

import stage11_workspace as ws


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class WorkspaceStagingTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.td.name)
        self.corpus = self.root / 'corpus'
        self.audio = self.root / 'campaign_audio'
        self.calib_src = self.root / 'calib_src'
        self.calib_dst = self.root / 'campaign' / 'calibration'
        for d in (self.corpus, self.calib_src):
            d.mkdir(parents=True)

    def tearDown(self):
        self.td.cleanup()

    def _main_entries(self, tracks=('111', '222')):
        self.data = {}
        entries = []
        for tid in tracks:
            blob = f'fake-mp3-{tid}'.encode()
            (self.corpus / f'{tid}.mp3').write_bytes(blob)
            self.data[tid] = blob
            entries.append({'track_id': tid, 'audio_sha256': _sha(blob)})
        return entries

    def test_stage_and_verify_main(self):
        entries = self._main_entries()
        res = ws.stage_main(self.corpus, self.audio, entries)
        self.assertEqual([r['status'] for r in res], ['staged', 'staged'])
        self.assertEqual((self.audio / '111.mp3').read_bytes(), self.data['111'])
        res2 = ws.stage_main(self.corpus, self.audio, entries)
        self.assertEqual([r['status'] for r in res2], ['verified', 'verified'])

    def test_missing_source_reported(self):
        entries = [{'track_id': '999', 'audio_sha256': _sha(b'x')}]
        res = ws.stage_main(self.corpus, self.audio, entries)
        self.assertEqual(res[0]['status'], 'missing_source')
        self.assertFalse((self.audio / '999.mp3').exists())

    def test_corrupt_source_not_staged(self):
        entries = self._main_entries(('111',))
        (self.corpus / '111.mp3').write_bytes(b'tampered')
        res = ws.stage_main(self.corpus, self.audio, entries)
        self.assertEqual(res[0]['status'], 'corrupt_source')
        self.assertFalse((self.audio / '111.mp3').exists())

    def test_conflicting_dest_never_overwritten(self):
        entries = self._main_entries(('111',))
        self.audio.mkdir(parents=True)
        (self.audio / '111.mp3').write_bytes(b'pre-existing-different')
        res = ws.stage_main(self.corpus, self.audio, entries)
        self.assertEqual(res[0]['status'], 'conflict')
        self.assertEqual((self.audio / '111.mp3').read_bytes(), b'pre-existing-different')

    def test_calibration_staging(self):
        (self.calib_src / 's6-0000.wav').write_bytes(b'wav0')
        entries = [{'track_id': 's6-0000', 'file': 's6-0000.wav'},
                   {'track_id': 's6-0001', 'file': 's6-0001.wav'}]
        res = ws.stage_calibration(self.calib_src, self.calib_dst, entries)
        self.assertEqual([r['status'] for r in res], ['staged', 'missing_source'])
        self.assertEqual((self.calib_dst / 's6-0000.wav').read_bytes(), b'wav0')
        # source untouched
        self.assertEqual((self.calib_src / 's6-0000.wav').read_bytes(), b'wav0')

    def test_report_counts(self):
        entries = self._main_entries()
        main_res = ws.stage_main(self.corpus, self.audio, entries)
        report = ws.build_report([], main_res, [], self.corpus, self.calib_src, self.audio)
        self.assertEqual(report['main_batch']['n'], 2)
        self.assertEqual(report['main_batch']['status_counts'], {'staged': 2})
        json.dumps(report)  # serialisable


if __name__ == '__main__':
    unittest.main()
