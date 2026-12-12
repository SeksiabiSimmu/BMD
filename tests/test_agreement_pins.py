"""Cross-copy agreement pins (S3-05), gap tests only — production untouched.

1. URL-query scrubber: helper._strip_url_queries and
   installer_core._strip_url_queries are two copies of the same logic (the
   installer copy says so in its comment). Existing suites pin each copy in
   isolation (test_app.UrlQueryStripTests, test_installer DownloadTests);
   nothing required them to agree with each other. This pins BOTH the compiled
   pattern strings AND the outputs on a shared corpus. Pattern equality is
   the stronger pin (output equality on a finite corpus could pass while a
   pattern edit diverges on an untested shape); output equality proves the
   identical patterns are actually wired to identical substitutions.
2. EDMA profiles: audio_core._EDMA_MAJOR/_MINOR vs key_experiment.EDMA_MAJOR/
   MINOR — the research copy must not drift from the shipped profile.
"""
import unittest

from support import ROOT  # noqa: F401  (puts app/helper + app/installer on sys.path,
# exactly as test_installer.py and test_key_experiment.py rely on)

import audio_core
import helper
import installer_core as ic
import key_experiment as kx

SIGNED = ('ERROR HTTP 403 https://rr1---sn-abc.googlevideo.com/videoplayback'
          '?expire=1893456000&ip=1.2.3.4&signature=ABCD.sig token')
SIGNED_CLEAN = 'ERROR HTTP 403 https://rr1---sn-abc.googlevideo.com/videoplayback token'

# (input, expected) — expected is the pinned current behaviour of BOTH copies.
CORPUS = [
    # signed googlevideo URL: query (effectively a credential) dropped
    (SIGNED, SIGNED_CLEAN),
    # userinfo dropped, fragment dropped
    ('see https://user:pass@host.example/dir/file?q=1#frag end',
     'see https://host.example/dir/file end'),
    # port kept; URL without query untouched
    ('x https://host.example:8443/a/b?x=1 y https://plain.example/noquery z',
     'x https://host.example:8443/a/b y https://plain.example/noquery z'),
    # scheme-relative dotted host
    ('redirect //cdn.example.com/videoplayback?sig=SECRET&x=1 end',
     'redirect //cdn.example.com/videoplayback end'),
    # file:/// URL
    ('open file:///C:/tmp/a.wav?sig=SECRET failed',
     'open file:///C:/tmp/a.wav failed'),
    # bare-? prose and no-URL text untouched (no scheme/host to match)
    ('what is this? a // b, really? yes.', 'what is this? a // b, really? yes.'),
    ('no urls here, just text.', 'no urls here, just text.'),
    # unicode in prose and path survives; only the query goes
    ('título https://host.example/ñandú?q=álbum&x=1 fin',
     'título https://host.example/ñandú fin'),
    # query-only tail, with fragment
    ('tail https://host.example/search?q=only#frag',
     'tail https://host.example/search'),
    # scheme/host case preserved; IPv6 literal with port
    ('HTTPS://HOST.example/Path?x=1 https://[::1]:8080/p?q=1',
     'HTTPS://HOST.example/Path https://[::1]:8080/p'),
]


class ScrubberAgreementTests(unittest.TestCase):
    def test_pattern_strings_are_identical(self):
        self.assertEqual(helper._URL_IN_TEXT.pattern, ic._URL_IN_TEXT.pattern)
        self.assertEqual(helper._URL_SCHEME_RELATIVE.pattern,
                         ic._URL_SCHEME_RELATIVE.pattern)

    def test_outputs_agree_and_match_pin_on_corpus(self):
        for given, expected in CORPUS:
            with self.subTest(given=given):
                self.assertEqual(helper._strip_url_queries(given), expected)
                self.assertEqual(ic._strip_url_queries(given), expected)
                self.assertEqual(helper._strip_url_queries(given),
                                 ic._strip_url_queries(given))


class EdmaAgreementTests(unittest.TestCase):
    def test_edma_profiles_agree_exactly(self):
        self.assertEqual(audio_core._EDMA_MAJOR, kx.EDMA_MAJOR)
        self.assertEqual(audio_core._EDMA_MINOR, kx.EDMA_MINOR)
        self.assertEqual(len(audio_core._EDMA_MAJOR), 12)
        self.assertEqual(len(audio_core._EDMA_MINOR), 12)


if __name__ == '__main__':
    unittest.main()
