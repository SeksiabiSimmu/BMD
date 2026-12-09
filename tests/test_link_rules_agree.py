"""The YouTube link rule exists three times: in the helper (helper.py), in the service worker
(background.js: canonicalVideo, used for the context menu and the keyboard shortcut) and in the code
the popup and the dashboard share (common.js). A link one of them accepts and another refuses is a
user-visible fault (a track the page offers and the helper rejects, or the reverse), so this test runs
the two JavaScript copies through node and requires all three to agree on a table of links.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

import support  # noqa: F401  (puts app/helper on sys.path, like every helper test)
import helper

ROOT = Path(__file__).resolve().parents[1]
EXTENSION = ROOT / 'app' / 'extension'
NODE = shutil.which('node')

VIDEO = 'dQw4w9WgXcQ'
WATCH = 'https://www.youtube.com/watch?v=' + VIDEO
PLAYLIST = 'https://www.youtube.com/playlist?list=PLtest123456'

# Every entry is checked as both a video link and a playlist link.
LINKS = [
    # video links, accepted
    WATCH,
    'https://youtube.com/watch?v=' + VIDEO,
    'https://m.youtube.com/watch?v=' + VIDEO,
    'https://music.youtube.com/watch?v=' + VIDEO + '&list=PLtest123456',
    'HTTPS://WWW.YOUTUBE.COM/watch?v=' + VIDEO,
    WATCH + '&t=42s',
    WATCH + '#playnext=true',
    WATCH + '&list=PLtest123456&index=2',
    'https://www.youtube.com/watch?list=PLtest123456&v=' + VIDEO,
    'https://www.youtube.com/watch?v=' + VIDEO + '&v=abcdefghijk',
    'https://www.youtube.com:443/watch?v=' + VIDEO,
    'https://youtu.be/' + VIDEO,
    'https://youtu.be/' + VIDEO + '?t=9',
    'https://youtu.be/' + VIDEO + '/',
    'https://youtu.be//' + VIDEO,
    'https://www.youtube.com/shorts/' + VIDEO,
    'https://www.youtube.com/shorts/' + VIDEO + '/',
    'https://www.youtube.com/shorts/' + VIDEO + '?feature=share',
    # video links, refused
    'http://www.youtube.com/watch?v=' + VIDEO,
    'https://www.youtube.com:8443/watch?v=' + VIDEO,
    'https://www.youtube.com:abc/watch?v=' + VIDEO,
    'https://user:pw@www.youtube.com/watch?v=' + VIDEO,
    'https://user@youtu.be/' + VIDEO,
    'https://www.youtube.com.evil.example/watch?v=' + VIDEO,
    'https://evil.example/redirect?u=' + WATCH,
    'https://www.youtube.com./watch?v=' + VIDEO,
    'https://www.youtube.com/watch?v=short',
    'https://www.youtube.com/watch?v=' + VIDEO + 'x',
    'https://www.youtube.com/watch?v=' + VIDEO[:10],
    'https://www.youtube.com/watch?v=' + VIDEO + '!x',
    'https://www.youtube.com/watch?v=' + VIDEO + '%20',
    'https://www.youtube.com/watch?v=',
    'https://www.youtube.com/watch',
    'https://www.youtube.com/watch?v[]=' + VIDEO,
    PLAYLIST,
    'https://www.youtube.com/',
    'https://youtu.be/',
    'https://youtu.be/' + VIDEO + '/extra',
    'https://youtu.be/' + VIDEO + '/playlist',
    'https://www.youtube.com/shorts',
    'https://www.youtube.com/shorts/no',
    'https://www.youtube.com/shorts/' + VIDEO + '/extra',
    'https://www.youtube.com/clip/' + VIDEO,
    'https://www.youtube.com/embed/' + VIDEO,
    'https://www.youtube.com/live/' + VIDEO,
    'https://vimeo.com/' + VIDEO,
    'javascript:alert(1)',
    'file:///' + VIDEO,
    'about:blank',
    '',
    'https://www.youtube.com/watch?v=' + 'a' * 2100,
    # playlist links, accepted
    PLAYLIST,
    'https://youtube.com/playlist?list=PLtest123456',
    'https://music.youtube.com/playlist?list=PLtest123456',
    'https://m.youtube.com/watch?v=' + VIDEO + '&list=PLtest123456',
    'https://www.youtube.com/watch?list=PLtest123456&v=' + VIDEO,
    'https://www.youtube.com/watch?list=PLtest123456',
    PLAYLIST + '&skip_prepaid_checkout=1',
    'https://www.youtube.com/playlist?list=ABCDEFGH',
    'https://www.youtube.com/playlist?list=' + 'L' * 128,
    # playlist links, refused
    'http://www.youtube.com/playlist?list=PLtest123456',
    'https://www.youtube.com:8443/playlist?list=PLtest123456',
    'https://user@www.youtube.com/playlist?list=PLtest123456',
    'https://www.youtube.com.evil.example/playlist?list=PLtest123456',
    'https://youtu.be/' + VIDEO + '?list=PLtest123456',
    'https://www.youtube.com/playlist',
    'https://www.youtube.com/playlist?list=',
    'https://www.youtube.com/playlist?list=short',
    'https://www.youtube.com/playlist?list=' + 'L' * 129,
    'https://www.youtube.com/playlist?list=PL test 123',
    'https://www.youtube.com/playlist?list=PLtest123456%2F',
    'https://www.youtube.com/',
    'https://www.youtube.com/shorts/' + VIDEO,
    None,
    42,
]

RUN_JS = r'''
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const dir = process.argv[1];
const common = require(path.join(dir, 'common.js'));
// canonicalVideo lives in the service worker, which cannot be required as a module (it needs the
// browser's chrome object as soon as it starts): take the function and the one constant it uses.
const src = fs.readFileSync(path.join(dir, 'background.js'), 'utf8');
const hosts = src.match(/^const WATCH_HOSTS = .*$/m);
const start = src.indexOf('function canonicalVideo(');
if (!hosts || start < 0) throw new Error('canonicalVideo or WATCH_HOSTS was not found in background.js');
const body = src.slice(start, src.indexOf('\n}\n', start) + 3);
const canonicalVideo = vm.runInNewContext(hosts[0] + '\n' + body + '\ncanonicalVideo', { URL });
const links = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(links.map((raw) => [common.videoUrl(raw), canonicalVideo(raw), common.playlistUrl(raw)])));
'''


@unittest.skipUnless(NODE, 'node is not installed')
class LinkRulesAgree(unittest.TestCase):
    def setUp(self):
        run = subprocess.run([NODE, '-e', RUN_JS, str(EXTENSION)], input=json.dumps(LINKS),
                             capture_output=True, text=True, check=True, timeout=60)
        self.javascript = json.loads(run.stdout)

    def test_video_links_agree_in_helper_service_worker_and_pages(self):
        for raw, (page, worker, _) in zip(LINKS, self.javascript):
            expected = helper.canonical_video(raw)
            self.assertEqual(page, expected, 'common.js videoUrl, link %r' % (raw,))
            self.assertEqual(worker, expected, 'background.js canonicalVideo, link %r' % (raw,))

    def test_playlist_links_agree_in_helper_and_pages(self):
        for raw, (_, _, page) in zip(LINKS, self.javascript):
            self.assertEqual(page, helper.canonical_playlist(raw), 'common.js playlistUrl, link %r' % (raw,))

    def test_the_table_exercises_both_answers(self):
        # A table on which everything is refused (or everything accepted) would prove nothing.
        helper_videos = sum(1 for raw in LINKS if helper.canonical_video(raw))
        helper_playlists = sum(1 for raw in LINKS if helper.canonical_playlist(raw))
        self.assertGreater(helper_videos, 10)
        self.assertGreater(helper_playlists, 5)
        self.assertGreater(len(LINKS) - helper_videos, 30, 'most links in the table are refused')
        self.assertEqual(sum(1 for page, _, _ in self.javascript if page), helper_videos)
        self.assertEqual(sum(1 for _, _, page in self.javascript if page), helper_playlists)


if __name__ == '__main__':
    unittest.main()
