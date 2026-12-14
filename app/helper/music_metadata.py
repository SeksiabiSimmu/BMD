"""Optional MusicBrainz lookup and Cover Art Archive download. Standard library only.

MusicBrainz is asked for the recording that best matches the title and the artist of a track.
The chosen recording and its release fill in album, album artist, track and disc number and
release date, and name the release whose front cover is downloaded from the Cover Art Archive.
MusicBrainz holds no tempo or key: those are measured from the audio (see audio_core.py).

A match is only applied when title and artist both agree closely. Anything else is reported as
unmatched and the YouTube tags stay as they are.
"""
import difflib
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import bmdfs

MUSICBRAINZ = 'https://musicbrainz.org/ws/2/recording/'
CAA = 'https://coverartarchive.org'
USER_AGENT = 'BraveMusicDownloader/3.1.0 ({}; https://github.com/SeksiabiSimmu/BMD)'
UUID = re.compile(r'^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$')
# YouTube names its automatic artist channels "Rick Astley - Topic" and label channels "... - VEVO".
_CHANNEL_SUFFIX = re.compile(r'\s*[-\u2013\u2014]\s*(topic|vevo|official(?:\s+(?:artist|channel|music|audio|video))?)\s*$', re.I)
# "Artist - Title" as uploaders write it in the video title.
_ARTIST_TITLE = re.compile(r'^(.{1,80}?)\s+[-\u2013\u2014:]\s+(.{1,120})$')
GENERIC_ARTISTS = ('', 'unknown artist', 'various artists', 'unknown', 'artist')
_LAST_REQUEST = 0.0
_THROTTLE = threading.Lock()
MAX_RESPONSE = 4_000_000
MAX_COVER = 6_000_000


# YouTube titles decorate the song: "(Official Video)", "[4K Remaster]", "(Official Music Video)".
# A bracket group is dropped when its whole content is such decoration; "(Live)" or "(feat. X)" stay.
_NOISE_GROUP = re.compile(r'\s*[\[({]([^()\[\]{}]{0,60})[\])}]')
_NOISE_WORDS = re.compile(r'^(?:official\s+)?(?:(?:music|lyric[s]?|full)\s+)?(?:video|audio|visualizer|lyrics?|'
                          r'remaster(?:ed)?(?:\s+\d{2,4}k)?|hd|4k|hq|mv|explicit|m/v)\b.*$', re.I)


def _strip_noise(s):
    return _NOISE_GROUP.sub(lambda m: '' if _NOISE_WORDS.match(m.group(1).strip()) else m.group(0), str(s or ''))


def _normalize(s):
    s = unicodedata.normalize('NFKC', _strip_noise(s)).casefold()
    s = re.sub(r'[^\w ]+', ' ', s, flags=re.UNICODE)
    return ' '.join(s.split())


def _ratio(a, b):
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def clean_artist(name):
    """The artist's name without YouTube's channel decorations ("- Topic", "- VEVO", "Official")."""
    return _CHANNEL_SUFFIX.sub('', str(name or '')).strip(' -\u2013\u2014|')


def split_artist_title(title, artist=''):
    """("Artist - Title", "Artist - Topic") -> ("Artist", "Title").

    Only a title whose left part names the same artist as the channel is split, so a song that
    merely contains a dash in its title is left alone.
    """
    match = _ARTIST_TITLE.match(str(title or ''))
    if not match:
        return None
    left, right = match.group(1), match.group(2)
    if left.strip().lower().endswith(('official', 'topic', 'vevo')):
        return None
    if _ratio(left, clean_artist(artist)) >= .8 or _normalize(clean_artist(artist)) in GENERIC_ARTISTS:
        return clean_artist(artist) or left.strip(), right.strip()
    return None


def _credit(entry, join=False):
    """artist-credit as one string (names only, or with MusicBrainz's own join phrases)."""
    credit = entry.get('artist-credit') or []
    parts = [x if isinstance(x, str) else x.get('name', '') for x in credit if isinstance(x, (str, dict))]
    if join:
        return ''.join(parts).strip()
    return ' '.join(p for p in parts if p and not p.strip().rstrip(',').islower()).strip()


def _lucene(s):
    # A quoted Lucene phrase, operators escaped, bounded in length.
    s = re.sub(r'[\x00-\x1f]', ' ', str(s or ''))[:160]
    return re.sub(r'([+\-&|!(){}\[\]^"~*?:\\/])', r'\\\1', s)


def _user_agent():
    contact = os.environ.get('BMD_MUSICBRAINZ_CONTACT', '').strip()[:120]
    contact = contact if ('@' in contact or contact.startswith('https://')) else 'personal local installation'
    return USER_AGENT.format(contact)


def _musicbrainz_request(url):
    global _LAST_REQUEST
    headers = {'User-Agent': _user_agent(), 'Accept': 'application/json'}
    with _THROTTLE:                                  # MusicBrainz asks for at most one request per second
        wait = 1.2 - (time.monotonic() - _LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        _LAST_REQUEST = time.monotonic()
        try:
            return _fetch_json(url, headers)
        except HTTPError as error:
            if error.code not in (502, 503, 504):     # the server asks busy clients to back off
                raise
            time.sleep(2.5)
            _LAST_REQUEST = time.monotonic()
            return _fetch_json(url, headers)


def _fetch_json(url, headers):
    with build_opener(_HttpsOnly()).open(Request(url, headers=headers), timeout=10) as reply:
        if reply.status != 200:
            raise ValueError('MusicBrainz returned a non-200 status')
        data = reply.read(MAX_RESPONSE + 1)
        if len(data) > MAX_RESPONSE:
            raise ValueError('MusicBrainz response too large')
        return json.loads(data)


class _HttpsOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        host = (url.hostname or '').lower()
        archive = host == 'archive.org' or host.endswith('.archive.org')
        if not (host in ('musicbrainz.org', 'coverartarchive.org') or archive) \
                or url.username or url.password:
            raise ValueError('Unexpected HTTP redirect target')
        if archive and url.scheme == 'http' and url.port in (None, 80):
            # The CAA still documents some HTTP archive.org redirects; upgrade, never send over HTTP.
            newurl = urlunsplit(('https', url.hostname, url.path, url.query, url.fragment))
        elif url.scheme != 'https' or url.port not in (None, 443):
            # Phase 3: port 80 is no longer accepted on an HTTPS URL (it was, by
            # accident, in the shared allowlist); only the archive http->https
            # upgrade above may start from port 80.
            raise ValueError('Unexpected HTTP redirect scheme')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _year(date):
    digits = str(date or '')[:4]
    return int(digits) if digits.isdigit() else None


_COMPILATION_TITLE = re.compile(
    r'\b(volume|vol\.?|best of|greatest( hits)?|hits?|collection|box( ?set)?|megamix|mixtape|anthology|'
    r'essential|ultimate|gold|icons?|legend(s|ary)?|millennium|number ?ones?|the singles|top \d+|party|'
    r'grind|workout|soundtrack|ost|cinema|movie|100|101|k-tel|telstar|various)\b|\blive\b|^\d{4}-\d{2}-\d{2}', re.I)


def _pick_release(recording, recording_id):
    """The release that most likely is the track's own original album, with its track data.

    MusicBrainz often does not flag compilations, so a compilation-looking title is penalized too.
    Among the rest, releases dated like the recording's first release win (that is the original
    album), albums above singles and EPs, official above bootlegs, single-disc above multi-disc.
    """
    first = _year(recording.get('first-release-date'))
    best = None
    for release in recording.get('releases', []):
        if not isinstance(release, dict) or not UUID.fullmatch(str(release.get('id', ''))):
            continue
        group = release.get('release-group') or {}
        types = group.get('secondary-types') or []
        date = release.get('date') or ''
        year = _year(date)
        track = None
        for medium in release.get('media') or []:
            for candidate in medium.get('track') or []:
                if candidate.get('id') == recording_id or _ratio(candidate.get('title'), recording.get('title')) >= .85:
                    track = (medium, candidate)
                    break
            if track:
                break
        title = (release.get('title') or '') + ' ' + (group.get('title') or '')
        score = (0 if _COMPILATION_TITLE.search(title) or 'Compilation' in types else 3,
                 3 if (first and year == first) else 1 if (first and year and abs(year - first) <= 2) else 0,
                 {'Album': 2, 'EP': 1}.get(group.get('primary-type'), 0),
                 1 if release.get('status') == 'Official' else 0,
                 -1 if len(release.get('media') or []) > 1 else 0,
                 -(year or 9999))
        if best is None or score > best[0]:
            best = (score, release, track)
    if best is None:
        return None, None, None
    medium = best[2][0] if best[2] else {}
    return best[1], medium, best[2][1] if best[2] else {}


def _rank(title, artist, payload):
    """Accepted candidates of a search, best first, as (confidence, recording, credited artist)."""
    ranked = []
    for result in payload.get('recordings', []):
        if not isinstance(result, dict) or not UUID.fullmatch(str(result.get('id', ''))) or result.get('video'):
            continue
        credited = _credit(result)
        title_sim = _ratio(title, result.get('title', ''))
        artist_sim = max(_ratio(artist, credited), max((_ratio(artist, n) for n in credited.split(' ft. ')), default=0),
                         _ratio(artist, ' '.join(credited.split()[:2])))
        try:
            mb_score = max(0, min(1, float(result.get('score', 0)) / 100))
        except (TypeError, ValueError):
            mb_score = 0
        confidence = .5 * title_sim + .35 * artist_sim + .15 * mb_score
        if title_sim >= .90 and artist_sim >= .80 and confidence >= .85:
            ranked.append((round(confidence, 3), result, credited))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return ranked


def _cache_path(cache_dir, title, artist):
    key = hashlib.sha256((_normalize(title) + '|' + _normalize(artist)).encode('utf-8')).hexdigest()
    return Path(cache_dir) / ('mb-' + key + '.json')


def match_track(tags, cache_dir, request_json=None):
    """Return (tags with the MusicBrainz values applied, match information).

    The information says "matched", "unmatched" (nothing agreed closely enough, or two different
    recordings tied), "unavailable" (MusicBrainz could not be reached) or "skipped".
    """
    updated = dict(tags)
    title, artist = clean_artist(tags.get('title')), clean_artist(tags.get('artist'))
    query_title = _strip_noise(title)
    info = {'status': 'skipped', 'confidence': 0, 'recording_id': '', 'release_id': '',
            'reason': 'Not enough track information'}
    if not _normalize(title) or not _normalize(artist) or _normalize(artist) in GENERIC_ARTISTS:
        return updated, info

    fetch = request_json or _musicbrainz_request
    path = _cache_path(cache_dir, title, artist)
    try:
        if path.exists() and time.time() - path.stat().st_mtime < 30 * 86400:
            payload = json.loads(path.read_text(encoding='utf-8'))
        else:
            query = 'artist:"' + _lucene(artist) + '" AND recording:"' + _lucene(query_title) + '"'
            url = MUSICBRAINZ + '?' + urlencode({'query': query, 'fmt': 'json', 'limit': 100})
            payload = fetch(url)
            if isinstance(payload, dict) and not payload.get('recordings'):
                # A search with both phrases can miss (an alias, a spelling); the title alone is wider.
                url = MUSICBRAINZ + '?' + urlencode({'query': 'recording:"' + _lucene(query_title) + '"',
                                                     'fmt': 'json', 'limit': 100})
                payload = fetch(url)
            if not isinstance(payload, dict) or not isinstance(payload.get('recordings'), list):
                raise ValueError('Unexpected MusicBrainz response')
            bmdfs.write_json_atomic(path, payload)
    except (OSError, HTTPError, URLError, ValueError, TimeoutError) as error:
        return updated, dict(info, status='unavailable', reason='MusicBrainz could not be reached (' + type(error).__name__ + ')')

    ranked = _rank(title, artist, payload)
    if not ranked:
        return updated, dict(info, status='unmatched', reason='No MusicBrainz recording agrees with this title and artist')
    best, rest = ranked[0], ranked[1:]
    best_song = _normalize(best[1].get('title')) + '|' + _normalize(best[2])
    if rest and best[0] - rest[0][0] < .03 \
            and _normalize(rest[0][1].get('title')) + '|' + _normalize(rest[0][2]) != best_song:
        return updated, dict(info, status='unmatched', reason='Two different recordings match equally well')
    confidence, credited = best[0], best[2]
    # One song is often split into several recording entries, one per release, each carrying only
    # its own release. Merge every entry of this song into one view before picking the album.
    releases, first_dates = {}, []
    for item_conf, item, item_artist in ranked:
        if item_conf < best[0] - .03 or _normalize(item.get('title')) + '|' + _normalize(item_artist) != best_song:
            continue
        if item.get('first-release-date'):
            first_dates.append(item['first-release-date'])
        for release in item.get('releases', []):
            if isinstance(release, dict) and UUID.fullmatch(str(release.get('id', ''))) and release['id'] not in releases:
                releases[release['id']] = release
    recording = dict(best[1], releases=list(releases.values()))
    if first_dates:
        recording['first-release-date'] = min(first_dates)
    release, medium, track = _pick_release(recording, recording['id'])
    updated['title'] = recording.get('title') or updated.get('title')
    updated['artist'] = credited or updated.get('artist')
    if release:
        updated['album'] = release.get('title') or updated.get('album', '')
        album_artist = _credit(release, join=True)
        if album_artist and 'various artists' not in album_artist.casefold():
            updated['album_artist'] = album_artist
        updated['date'] = release.get('date') or updated.get('date', '')
        if track.get('number'):
            updated['track_number'] = str(track['number']).split('/')[0]
        if medium.get('position'):
            updated['disc_number'] = str(medium['position'])
        audio_mediums = [m for m in release.get('media') or []
                         if isinstance(m, dict) and (m.get('track-count') or m.get('tracks'))]
        if len(audio_mediums) > 1:
            updated['disc_total'] = str(len(audio_mediums))
        else:
            updated.pop('disc_total', None)   # single-audio-disc release: no stale total from the source
        if medium.get('track-count') or release.get('track-count'):
            updated['total_tracks'] = str(medium.get('track-count') or release.get('track-count'))
    elif recording.get('first-release-date'):
        updated['date'] = recording['first-release-date']
    artists = [x.get('artist') for x in recording.get('artist-credit', []) if isinstance(x, dict)]
    updated['musicbrainz_recording_id'] = recording['id']
    updated['musicbrainz_release_id'] = release['id'] if release else ''
    if artists and isinstance(artists[0], dict) and UUID.fullmatch(str(artists[0].get('id', ''))):
        updated['musicbrainz_artist_id'] = artists[0]['id']
    return updated, dict(info, status='matched', confidence=confidence, recording_id=recording['id'],
                         release_id=updated['musicbrainz_release_id'], reason='Title and artist agree with MusicBrainz')


def fetch_cover(release_id, target_file, fetch_bytes=None):
    """Download the front cover of a MusicBrainz release from the Cover Art Archive.

    Returns the bytes of a JPEG image, or None. Only the Cover Art Archive is contacted.
    """
    if not isinstance(release_id, str) or not UUID.fullmatch(release_id):
        return None
    url = f'{CAA}/release/{release_id}/front-500'
    try:
        if fetch_bytes is None:
            req = Request(url, headers={'User-Agent': _user_agent()})
            with build_opener(_HttpsOnly()).open(req, timeout=15) as reply:
                data = reply.read(MAX_COVER + 1)
        else:
            data = fetch_bytes(url)
        if not isinstance(data, bytes) or not 8 < len(data) <= MAX_COVER or not data.startswith(b'\xff\xd8\xff'):
            return None
        return data
    except (OSError, HTTPError, URLError, TimeoutError, ValueError):
        return None
