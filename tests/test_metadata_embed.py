"""Embedded-metadata integration: encode real audio, embed, read back independently.

The shipped writers are audio_core.encode_command (FFmpeg -metadata, FLAC/MP3) and
embed_wav_metadata (ID3 chunk injected into WAV; FFmpeg's muxer writes the RIFF INFO
list). Verification here never trusts the writer: tags are read back with ffprobe's
JSON output (and mutagen when available), i.e. how other software sees the files.
"""
import json
import os
import shutil
import struct
import subprocess
import unittest
from pathlib import Path

from support import tmpdir

import audio_core


def _media_tools_on_path():
    if shutil.which('ffmpeg') and shutil.which('ffprobe'):
        return
    folders = [os.environ.get('BMD_TEST_TOOLS')] if os.environ.get('BMD_TEST_TOOLS') else []
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        folders.append(str(Path(os.environ['LOCALAPPDATA']) / 'BraveMusicDownloader' / 'app' / 'tools'))
    exe = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    for folder in folders:
        if (Path(folder) / exe).is_file():
            os.environ['PATH'] = folder + os.pathsep + os.environ.get('PATH', '')
            return


_media_tools_on_path()
HAS_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'
FFPROBE = shutil.which('ffprobe') or 'ffprobe'

TAGS = {
    'title': 'Probe Song', 'artist': 'Probe Artist', 'album': 'Probe Album',
    'album_artist': 'Probe AA', 'date': '20240115', 'genre': 'Electronic',
    'track_number': '3', 'total_tracks': '12', 'disc_number': '1', 'disc_total': '2',
    'composer': 'Probe Composer', 'publisher': 'Probe Label', 'isrc': 'USRC1234567',
    'bpm': 128, 'key': 'Am', 'source_url': 'https://www.youtube.com/watch?v=abcdefghijk',
}


def riff_chunks(path):
    raw = Path(path).read_bytes()
    assert raw[:4] == b'RIFF' and raw[8:12] == b'WAVE', 'not a RIFF/WAVE file'
    out, pos = [], 12
    while pos + 8 <= len(raw):
        size = struct.unpack('<I', raw[pos + 4:pos + 8])[0]
        out.append((raw[pos:pos + 4], raw[pos + 8:pos + 8 + size]))
        pos += 8 + size + (size & 1)
    return out


def probe(path):
    raw = subprocess.run([FFPROBE, '-v', 'quiet', '-print_format', 'json',
                          '-show_format', '-show_streams', str(path)],
                         capture_output=True, text=True, check=True).stdout
    info = json.loads(raw)
    tags = {str(k).lower(): str(v) for k, v in info.get('format', {}).get('tags', {}).items()}
    pictures = [s for s in info.get('streams', [])
                if s.get('codec_type') == 'video' and s.get('disposition', {}).get('attached_pic')]
    return tags, pictures, info


@unittest.skipUnless(HAS_FFMPEG, 'ffmpeg/ffprobe not available')
class MetadataEmbedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.src = self.tmp / 'src.wav'
        subprocess.run([FFMPEG, '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        'sine=frequency=440:duration=2', '-ar', '48000', str(self.src)], check=True)
        self.cover = self.tmp / 'cover.jpg'
        subprocess.run([FFMPEG, '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        'color=c=red:s=64x64:d=0.1', '-frames:v', '1', str(self.cover)], check=True)
        self.cover_bytes = self.cover.read_bytes()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def encode(self, fmt, tags):
        out = self.tmp / f'enc.{fmt}'
        cover = self.cover if fmt in ('flac', 'mp3') else None
        cmd = audio_core.encode_command(self.src, out, tags, fmt, False, 48000,
                                        ffmpeg=FFMPEG, cover=cover)
        subprocess.run(cmd, check=True, capture_output=True)
        return out

    def assert_full_tags(self, tags, allowed_key_names):
        self.assertEqual(tags.get('title'), 'Probe Song')
        self.assertEqual(tags.get('artist'), 'Probe Artist')
        self.assertEqual(tags.get('album'), 'Probe Album')
        self.assertEqual(tags.get('album_artist'), 'Probe AA')
        self.assertEqual(tags.get('genre'), 'Electronic')
        self.assertEqual(tags.get('track'), '3/12')
        self.assertEqual(tags.get('disc'), '1/2')
        self.assertEqual(tags.get('composer'), 'Probe Composer')
        self.assertEqual(tags.get('publisher'), 'Probe Label')
        self.assertEqual(tags.get('tbpm') or tags.get('bpm'), '128')
        self.assertIn(tags.get('tkey') or tags.get('initialkey') or tags.get('key'), ('Am',))
        self.assertTrue(any(tags.get(k) == 'USRC1234567' for k in allowed_key_names), tags)

    def test_wav_riff_info_and_id3_travel_together(self):
        out = self.encode('wav', TAGS)
        self.assertTrue(audio_core.embed_wav_metadata(out, TAGS, self.cover_bytes))
        chunks = riff_chunks(out)
        ids = [cid for cid, _ in chunks]
        self.assertIn(b'id3 ', ids, 'the injected ID3 chunk is present')
        info_lists = [payload for cid, payload in chunks if cid == b'LIST' and payload[:4] == b'INFO']
        self.assertTrue(info_lists, 'FFmpeg wrote the RIFF INFO list from the same tags')
        self.assertIn(b'INAM', info_lists[0])
        tags, pictures, info = probe(out)
        self.assert_full_tags(tags, ('tsrc', 'isrc'))
        self.assertTrue(pictures, 'APIC artwork is readable as an attached picture')
        self.assertAlmostEqual(float(info['format']['duration']), 2.0, delta=0.5)

    def test_flac_vorbis_comments_and_picture(self):
        out = self.encode('flac', TAGS)
        tags, pictures, _ = probe(out)
        self.assert_full_tags(tags, ('isrc',))
        self.assertEqual(tags.get('date'), '20240115')
        self.assertTrue(pictures, 'the FLAC picture block is readable')

    def test_mp3_id3_and_picture(self):
        out = self.encode('mp3', TAGS)
        tags, pictures, _ = probe(out)
        self.assert_full_tags(tags, ('isrc', 'tsrc'))
        self.assertTrue(pictures, 'the MP3 APIC frame is readable')

    def test_from_info_extracts_extended_fields_and_prefers_release_year(self):
        info = {'track': 'Song', 'artist': 'Artist', 'album': 'Alb', 'album_artist': 'AA',
                'track_number': 3, 'disc_number': 1, 'disc_total': 2,
                'release_year': 2020, 'upload_date': '20240115', 'genre': 'Electronic',
                'composer': 'Comp', 'publisher': 'Pub', 'isrc': 'USRC1234567',
                'id': 'abcdefghijk', 'acodec': 'aac'}
        tags = audio_core.metadata_from_info(info, 'https://www.youtube.com/watch?v=abcdefghijk')
        self.assertEqual(tags['album_artist'], 'AA')
        self.assertEqual(tags['disc_number'], '1')
        self.assertEqual(tags['disc_total'], '2')
        self.assertEqual(tags['composer'], 'Comp')
        self.assertEqual(tags['publisher'], 'Pub')
        self.assertEqual(tags['isrc'], 'USRC1234567')
        self.assertEqual(tags['date'], '2020', 'release year wins over upload date')

    def test_placeholder_artist_is_not_embedded(self):
        tags = dict(TAGS, artist='Unknown artist', album_artist='Unknown Artist')
        flac = self.encode('flac', tags)
        got, _, _ = probe(flac)
        self.assertNotIn('artist', got, 'the fallback placeholder is a display value, not a tag')
        self.assertNotIn('album_artist', got)

    def test_unicode_metadata_roundtrips(self):
        tags = dict(TAGS, title='Tëst Sóng – 你好', artist='Ünïcödé Bänd', album='日本語 Album')
        flac = self.encode('flac', tags)
        got, _, _ = probe(flac)
        self.assertEqual(got.get('title'), 'Tëst Sóng – 你好')
        self.assertEqual(got.get('artist'), 'Ünïcödé Bänd')
        self.assertEqual(got.get('album'), '日本語 Album')

    def test_placeholder_artist_not_embedded_in_wav_either(self):
        # Both WAV containers derive from the same tag dict: neither RIFF INFO (via the
        # encoder args) nor the injected ID3 chunk may carry the placeholder.
        tags = dict(TAGS, artist='Unknown artist')
        out = self.encode('wav', tags)
        self.assertTrue(audio_core.embed_wav_metadata(out, tags, None))
        got, _, _ = probe(out)
        self.assertNotIn('artist', got)

    def test_unicode_wav_title_roundtrips(self):
        tags = dict(TAGS, title='Tëst Sóng – 你好')
        out = self.encode('wav', tags)
        self.assertTrue(audio_core.embed_wav_metadata(out, tags, None))
        got, _, _ = probe(out)
        self.assertEqual(got.get('title'), 'Tëst Sóng – 你好')

    def test_missing_fields_stay_absent(self):
        out = self.encode('flac', {'title': 'Only Title'})
        tags, _, _ = probe(out)
        self.assertEqual(tags.get('title'), 'Only Title')
        for absent in ('composer', 'publisher', 'isrc', 'tbpm', 'bpm', 'album_artist'):
            self.assertNotIn(absent, tags)

    def test_reembedding_replaces_the_id3_chunk(self):
        out = self.encode('wav', TAGS)
        self.assertTrue(audio_core.embed_wav_metadata(out, TAGS, None))
        self.assertTrue(audio_core.embed_wav_metadata(out, TAGS, self.cover_bytes))
        ids = [cid for cid, _ in riff_chunks(out)]
        self.assertEqual(ids.count(b'id3 '), 1, 're-embedding replaces, never duplicates')

    def test_audio_stays_decodable_after_embedding(self):
        out = self.encode('wav', TAGS)
        self.assertTrue(audio_core.embed_wav_metadata(out, TAGS, self.cover_bytes))
        r = subprocess.run([FFMPEG, '-v', 'error', '-i', str(out), '-f', 'null', '-'],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])

    def test_mutagen_reads_what_ffprobe_read(self):
        try:
            import mutagen
            from mutagen.flac import FLAC
            from mutagen.id3 import ID3
        except ImportError:
            self.skipTest('mutagen not installed (independent-reader layer is optional)')
        flac = self.encode('flac', TAGS)
        audio = FLAC(flac)
        self.assertEqual(audio.get('TITLE'), ['Probe Song'])
        self.assertEqual(audio.get('TBPM'), ['128'])
        self.assertTrue(audio.pictures, 'mutagen sees the FLAC picture')
        mp3 = self.encode('mp3', TAGS)
        id3 = ID3(mp3)
        self.assertIn('TIT2', id3)
        self.assertIn('TBPM', id3)
        self.assertTrue(any(k.startswith('APIC') for k in id3), 'mutagen sees the APIC frame')
        self.assertTrue(mutagen.File(flac) is not None)


if __name__ == '__main__':
    unittest.main()
