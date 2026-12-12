"""Characterization pins for the offline-pure functions in
app/helper/music_metadata.py (S3-05). Purity was inspected, not assumed:
clean_artist / split_artist_title (and the private helpers they compose:
_strip_noise, _normalize) touch no network, filesystem, clock, or environment;
_credit, _lucene and _year are likewise pure dict/string transforms.
Deliberately NOT tested here: _musicbrainz_request/_fetch_json (network),
match_track (filesystem cache + network), fetch_cover (network — its
fetch_bytes seam would mean mocking the network function, which the project
rules forbid), _user_agent (reads BMD_MUSICBRAINZ_CONTACT env), _rank and
_pick_release (also pure, but internal ranking internals outside this brief).
Expected values are the CURRENT behaviour, probed before pinning — including
the quirks noted inline.
"""
import unittest

from support import tmpdir  # noqa: F401  (importing support puts app/helper on sys.path)

import music_metadata as mm


class CleanArtistTests(unittest.TestCase):
    def test_channel_decorations_are_removed(self):
        cases = [
            ('Rick Astley - Topic', 'Rick Astley'),
            ('Some Artist - VEVO', 'Some Artist'),
            ('Y - Official Artist', 'Y'),
            ('Artist - Official', 'Artist'),
            ('Artist - Official Music', 'Artist'),
            ('A - topic', 'A'),  # case-insensitive
        ]
        for given, expected in cases:
            with self.subTest(given=given):
                self.assertEqual(mm.clean_artist(given), expected)

    def test_non_decorated_and_edge_inputs(self):
        cases = [
            ('  Plain Name  ', 'Plain Name'),
            ('A |', 'A'),  # trailing separator chars stripped
            ('', ''),
            (None, ''),
            (123, '123'),  # non-str coerced via str(name or '')
            ('- Topic', ''),
            # Suffix must END the name: a parenthesised tail defeats the match.
            ('X - VEVO (Official)', 'X - VEVO (Official)'),
        ]
        for given, expected in cases:
            with self.subTest(given=given):
                self.assertEqual(mm.clean_artist(given), expected)


class SplitArtistTitleTests(unittest.TestCase):
    def test_splits_when_left_side_names_the_channel_artist(self):
        cases = [
            (('Rick Astley - Never Gonna Give You Up', 'Rick Astley - Topic'),
             ('Rick Astley', 'Never Gonna Give You Up')),
            (('Artist – Title', 'Artist - Topic'), ('Artist', 'Title')),  # en-dash
            (('Artist - Title: Subtitle', 'Artist'), ('Artist', 'Title: Subtitle')),
            # Featured-artist text is preserved verbatim on both sides; the
            # split does not strip "(feat. ...)" decoration from the title.
            (('Artist - Song (feat. Guest)', 'Artist'), ('Artist', 'Song (feat. Guest)')),
            (('A ft. B - Song', 'A ft. B'), ('A ft. B', 'Song')),
            # Noise decoration stays in the returned title: _normalize (which
            # strips "(Official Video)") only feeds the similarity ratio.
            (('Artist - Song (Official Video)', 'Artist - Topic'),
             ('Artist', 'Song (Official Video)')),
        ]
        for (title, artist), expected in cases:
            with self.subTest(title=title, artist=artist):
                self.assertEqual(mm.split_artist_title(title, artist), expected)

    def test_generic_or_missing_artist_splits_on_the_left_hand_side(self):
        # '' / None channel artist counts as generic: the left side is used.
        self.assertEqual(mm.split_artist_title('Any Left - Title', ''),
                         ('Any Left', 'Title'))
        self.assertEqual(mm.split_artist_title('Any Left - Title', None),
                         ('Any Left', 'Title'))
        # Quirk pinned as-is: a generic but non-empty placeholder name is
        # returned verbatim (clean_artist(artist) is truthy, so `or left`
        # never fires) even though it triggered the generic branch.
        self.assertEqual(mm.split_artist_title('Any Left - Title', 'Unknown Artist'),
                         ('Unknown Artist', 'Title'))

    def test_no_split_cases(self):
        cases = [
            ('Someone Else - Title', 'Rick Astley'),   # left names a different artist
            ('A - Song', 'A ft. B'),                   # ratio vs credited artist < .8
            ('Official - Title', 'Official'),          # left endswith official/topic/vevo
            ('X Topic - Title', 'X Topic'),            # left endswith topic
            ('Title Only', 'Artist'),                  # no separator
            ('Artist-Tight', 'Artist'),                # separator needs surrounding spaces
            ('Artist: Title', 'Artist'),               # colon needs a space BEFORE it (\s+[:])
            (None, 'Artist'),
            ('', 'Artist'),
        ]
        for title, artist in cases:
            with self.subTest(title=title, artist=artist):
                self.assertIsNone(mm.split_artist_title(title, artist))


class PureHelperTests(unittest.TestCase):
    """Private pure helpers the public functions compose (characterization)."""

    def test_strip_noise_drops_only_decoration_groups(self):
        self.assertEqual(mm._strip_noise('Song [4K Remaster] (Live)'), 'Song (Live)')
        self.assertEqual(mm._normalize('Song (Official Video)'), 'song')

    def test_credit_names_only_drops_lowercase_lone_names(self):
        entry = {'artist-credit': [{'name': 'A'}, {'name': 'B', 'joinphrase': ' & '},
                                   {'name': 'c'}]}
        # Names-only mode drops the lowercase lone credit 'c' (quirk pinned).
        self.assertEqual(mm._credit(entry), 'A B')
        # join=True concatenates names only; joinphrases are not included.
        self.assertEqual(mm._credit(entry, join=True), 'ABc')
        self.assertEqual(mm._credit({}), '')

    def test_lucene_escapes_operators_and_bounds_length(self):
        self.assertEqual(mm._lucene('a+b"c'), 'a\\+b\\"c')
        self.assertEqual(len(mm._lucene('x' * 500)), 160)  # input bounded to 160 chars

    def test_year_takes_first_four_digits(self):
        self.assertEqual(mm._year('2024-01-01'), 2024)
        self.assertEqual(mm._year('99'), 99)  # short numeric prefix kept as-is (quirk)
        self.assertIsNone(mm._year(''))
        self.assertIsNone(mm._year(None))
        self.assertIsNone(mm._year('abcd'))


if __name__ == '__main__':
    unittest.main()
