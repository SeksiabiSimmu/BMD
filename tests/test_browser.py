"""The extension in a real browser: loaded unpacked into Chromium through Playwright.

Optional suite. It runs only where Playwright (the Python package) and its Chromium build are
installed, and is skipped elsewhere with the reason:

    pip install playwright==1.66.0 && playwright install chromium   # pinned to match CI
    python -m unittest test_browser                 # from the tests folder

Environment: ``BMD_TEST_BROWSER=1`` turns "not installed" into a failure (for a machine that is
supposed to have it); ``BMD_TEST_CHROMIUM=<executable>`` loads the extension into another
Chromium-based browser instead of Playwright's build (Brave, for instance); ``BMD_TEST_SHOTS=<folder>``
saves a screenshot of each page there.

What is real here: Manifest V3 registration, the service worker's life, the permissions the browser
actually grants, both pages rendered by the browser's CSS engine, and the content script running in
its isolated world on YouTube-shaped pages. What is not: the pages are served from this file (so
nothing is fetched from YouTube), the native helper is whatever this machine has registered for the
pinned extension ID, and the toolbar popup, context menus and the keyboard shortcut cannot be driven
headlessly. Most checks accept either helper state and say which one they saw; the one that clicks
the page button is skipped when a helper is installed, because the click would add a job to the
real queue.
"""
import json
import os
import shutil
import time
import unittest
from pathlib import Path

from installer_support import EXT_ID
from support import ROOT, tmpdir

DEMANDED = os.environ.get('BMD_TEST_BROWSER') == '1'
SHOTS = os.environ.get('BMD_TEST_SHOTS')
ALARM = 'bmd-v2-queue-watch'
BUTTON = 'brave-music-download-wav'
HOSTS = ('https://www.youtube.com/**', 'https://youtube.com/**', 'https://m.youtube.com/**',
         'https://music.youtube.com/**')
WATCH = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Some track - YouTube</title></head>
<body style="background:#0f0f0f;color:#eee;font:14px Roboto,Arial,sans-serif"><h1 id="title">Some track</h1>
<ytd-watch-metadata><div id="actions" style="display:flex;gap:8px;padding:12px">
<div id="top-level-buttons-computed" style="display:flex;gap:8px"></div></div></ytd-watch-metadata>
</body></html>"""
# Every other page of the mock site: navigation targets, to prove the button follows the URL.
OTHER = ("<!doctype html><html><head><meta charset='utf-8'><title>YouTube</title></head><body><h1>Home</h1>"
         "<ytd-watch-metadata><div id='top-level-buttons-computed'></div></ytd-watch-metadata></body></html>")
PAGES = {'overview': 'Overview', 'downloads': 'Download queue', 'library': 'Music library',
         'analytics': 'Analytics', 'assistant': 'AI assistant',
         'settings': 'Audio settings', 'diagnostics': 'Diagnostics'}
PROFILES = {'wav': ['24', '24-bit PCM WAV'], 'flac': ['24', '24-bit FLAC'], 'mp3': ['320', 'MP3 · 320 kbps']}
HOST_SETTLED = "() => { const t = document.getElementById('hostStatus').textContent; return !!t && !t.startsWith('Checking'); }"
DASH_SETTLED = "() => { const t = document.getElementById('connection').textContent; return !!t && t !== 'Checking helper'; }"
# Anything laid out beyond the right edge of the viewport and not clipped by a scroller that is
# itself inside it (ids or classes of the first few).
BEYOND_EDGE = """() => {
  const edge = document.documentElement.clientWidth;
  const clipped = (node) => {
    for (let box = node.parentElement; box && box !== document.body; box = box.parentElement)
      if (getComputedStyle(box).overflowX !== 'visible') return box.getBoundingClientRect().right <= edge + 1;
    return false;
  };
  return [...document.querySelectorAll('body *')]
    .filter((node) => node.getClientRects().length && node.getBoundingClientRect().right > edge + 1 && !clipped(node))
    .map((node) => node.id || node.className || node.tagName).slice(0, 8);
}"""


# YouTube Music watch page: the player bar with its right-controls cluster (volume slider first).
# The regression this pins: the page button used to be appended INTO this cluster, widening it and
# crushing the 100px volume slider; it must now float in a shadow host above the bar instead.
MUSIC_WATCH = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Some track - YouTube Music</title></head>
<body style="background:#0f0f0f;color:#eee;font:14px Roboto,Arial,sans-serif"><h1 id="title">Some track</h1>
<ytmusic-player-bar style="position:fixed;left:0;right:0;bottom:0;height:72px;display:flex;align-items:center;background:#212121">
<div class="middle-controls" style="flex:1"></div>
<div class="right-controls" style="display:flex;align-items:center;flex:0 0 auto">
<div id="volume-slider" role="slider" aria-label="Volume" aria-valuenow="100" tabindex="0" style="width:100px;height:32px"></div>
<div style="width:120px;height:36px"></div>
</div></ytmusic-player-bar>
</body></html>"""
MUSIC_HOST = 'brave-music-download-wav-host'


def serve(route):
    """Answer every request for the YouTube hosts from here."""
    url = route.request.url
    if 'music.youtube.com' in url and '/watch?v=' in url:
        body = MUSIC_WATCH
    else:
        body = WATCH if ('/watch?' in url or '/shorts/' in url) else OTHER
    route.fulfill(status=200, content_type='text/html; charset=utf-8', body=body)


def skip(reason, required=False):
    """Skip this test, unless it is an infrastructure requirement and BMD_TEST_BROWSER=1
    demanded the browser: a run that was asked for the browser must not look like a pass
    when the browser itself is missing. Helper-state skips (this machine has a helper, or
    has none) are facts about the machine, not missing infrastructure, so they stay skips.
    """
    raise unittest.SkipTest(reason) if not (required and DEMANDED) else AssertionError(reason)


class ExtensionInChromium(unittest.TestCase):
    """One browser for the whole class: launching it is the expensive part."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            from playwright.sync_api import Error as PlaywrightError
        except ImportError:
            skip('Playwright for Python is not installed (pip install playwright); the browser check did not run', required=True)
        cls.extension = ROOT / 'app' / 'extension'
        cls.manifest = json.loads((cls.extension / 'manifest.json').read_text(encoding='utf-8'))
        cls.base = 'chrome-extension://' + EXT_ID + '/'
        cls.folder = tmpdir()
        cls.shots = Path(SHOTS) if SHOTS else None
        if cls.shots:
            cls.shots.mkdir(parents=True, exist_ok=True)
        # Playwright keeps its own scratch files in the temp folder of its driver process. Point that
        # at this class's own folder (removed below) and restore the variable afterwards: the Wine
        # tests of the other modules must not see it.
        cls.saved_tmpdir = os.environ.get('TMPDIR')
        os.environ['TMPDIR'] = str(cls.folder)
        options = {'headless': True}
        if os.environ.get('BMD_TEST_CHROMIUM'):
            options['executable_path'] = os.environ['BMD_TEST_CHROMIUM']
        else:
            options['channel'] = 'chromium'            # the full browser: extensions need it, not the headless shell
        cls.manager = sync_playwright().start()
        try:
            cls.context = cls.manager.chromium.launch_persistent_context(
                str(cls.folder / 'profile'), viewport={'width': 1280, 'height': 800}, **options,
                args=['--disable-extensions-except=' + str(cls.extension), '--load-extension=' + str(cls.extension),
                      '--disable-dev-shm-usage', '--disable-crash-reporter'])
        except PlaywrightError as exc:
            cls.context = None
            cls.tearDownClass()
            skip('Chromium for Playwright could not start (playwright install chromium): ' + str(exc).splitlines()[0], required=True)
        cls.browser = cls.context.browser.version if cls.context.browser else 'unknown'
        cls.events = []
        for pattern in HOSTS:
            cls.context.route(pattern, serve)

        cls.context.on('serviceworker', lambda worker: cls.watch(worker, 'service worker'))
        popup = cls.page('popup')
        popup.set_viewport_size({'width': 420, 'height': 640})
        popup.goto(cls.base + 'popup.html')

        worker, deadline = None, time.time() + 30
        while worker is None and time.time() < deadline:
            worker = next((w for w in cls.context.service_workers if w.url.startswith(cls.base)), None)
            if worker is None:
                time.sleep(0.2)
        if worker is None:
            seen = [w.url for w in cls.context.service_workers]
            cls.tearDownClass()
            raise AssertionError('the extension\'s service worker never started; does this browser honour '
                                 '--load-extension? workers seen: ' + str(seen))
        cls.worker = worker
        # Which helper this machine has: none at all, a working one, or one that is too old.
        popup.wait_for_function(HOST_SETTLED, timeout=20000, polling=100)
        text = popup.locator('#hostStatus').inner_text()
        popup.close()
        if text.startswith('Connected via Native Messaging'):
            cls.helper = 'installed'
        elif 'setup again to repair it' in text:
            cls.helper = 'absent'
        else:
            cls.helper = 'other: ' + text

    @classmethod
    def restore_tmpdir(cls):
        if cls.saved_tmpdir is None:
            os.environ.pop('TMPDIR', None)
        else:
            os.environ['TMPDIR'] = cls.saved_tmpdir

    @classmethod
    def tearDownClass(cls):
        """Closes the browser and removes the profile; safe to call more than once."""
        manager, cls.manager = getattr(cls, 'manager', None), None
        if manager is not None:
            try:
                if getattr(cls, 'context', None) is not None:
                    cls.context.close()
                    cls.context = None
            finally:
                manager.stop()
        folder, cls.folder = getattr(cls, 'folder', None), None
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
            cls.restore_tmpdir()

    @classmethod
    def watch(cls, target, name):
        """Record every error, warning and uncaught exception a target reports."""
        def note(kind, text):
            cls.events.append(f'{name}: {kind}: {text}')
        target.on('console', lambda message: note('console.' + message.type, message.text)
                  if message.type in ('error', 'warning') else None)
        target.on('pageerror', lambda error: note('exception', error))

    @classmethod
    def page(cls, name):
        """A new, watched tab."""
        page = cls.context.new_page()
        cls.watch(page, name)
        return page

    @classmethod
    def open_popup(cls, width=420):
        """The popup page as a tab (the toolbar popup itself cannot be opened headlessly)."""
        page = cls.page('popup')
        page.set_viewport_size({'width': width, 'height': 640})
        page.goto(cls.base + 'popup.html')
        page.wait_for_function(HOST_SETTLED, timeout=20000, polling=100)
        return page

    @classmethod
    def open_dashboard(cls, width=1280):
        page = cls.page('dashboard')
        page.set_viewport_size({'width': width, 'height': 800})
        page.goto(cls.base + 'dashboard.html')
        page.wait_for_function(DASH_SETTLED, timeout=20000, polling=100)
        return page

    @classmethod
    def shot(cls, page, name):
        if cls.shots:
            page.screenshot(path=str(cls.shots / (name + '.png')), full_page=True)

    # ------------------------------------------------------------------ worker and permissions ----

    def test_the_service_worker_runs_under_the_pinned_id(self):
        self.assertEqual(self.worker.url, self.base + 'background.js')
        self.assertEqual(self.worker.evaluate('() => chrome.runtime.id'), EXT_ID)

    def test_the_browser_meets_the_minimum_version_of_the_manifest(self):
        major = int(self.browser.split('.')[0])
        self.assertGreaterEqual(major, int(self.manifest['minimum_chrome_version']), self.browser)

    def test_the_browser_is_given_the_release_version_and_no_permission_beyond_the_manifest(self):
        manifest = self.worker.evaluate('() => chrome.runtime.getManifest()')
        self.assertEqual(manifest['version'], self.manifest['version'])
        self.assertEqual(manifest['manifest_version'], 3)
        granted = self.worker.evaluate('() => new Promise(done => chrome.permissions.getAll(done))')
        self.assertEqual(sorted(granted['permissions']), sorted(self.manifest['permissions']), granted)
        self.assertEqual(sorted(granted['origins']), sorted(self.manifest['host_permissions']), granted)

    def test_the_queue_alarm_is_registered(self):
        alarms = self.worker.evaluate('() => new Promise(done => chrome.alarms.getAll(done))')
        self.assertEqual([(a['name'], a.get('periodInMinutes')) for a in alarms], [(ALARM, 1)])

    # ------------------------------------------------------------------------------- the pages ----

    def test_the_pages_show_the_installed_version_read_from_the_manifest(self):
        # Regression: the popup of the 2.5.0 build said "v2.4", the 2.3.0 pages said "v2.0".
        expected = 'v' + self.manifest['version']
        popup = self.open_popup()
        self.addCleanup(popup.close)
        self.assertEqual(popup.locator('.version').inner_text(), expected)
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        self.assertEqual(dash.locator('#appVersion').inner_text(), expected)

    def test_the_popup_fits_its_own_width_in_every_state(self):
        # The popup is 405 px wide by stylesheet (popup.css); the browser never makes it narrower, so
        # the question is whether every pane stays inside that width.
        popup = self.open_popup(405)
        self.addCleanup(popup.close)
        for tab in ('track', 'playlist', 'queue'):
            popup.click('.tab[data-tab="%s"]' % tab)
            layout = popup.evaluate("""() => ({scroll: document.body.scrollWidth, inside: document.body.clientWidth})""")
            self.assertLessEqual(layout['scroll'], layout['inside'], f'{tab} pane: the popup scrolls sideways: {layout}')
            self.assertEqual(popup.evaluate(BEYOND_EDGE), [], f'{tab} pane: elements laid out beyond the right edge')
            self.shot(popup, 'popup-' + tab)
        popup.click('.tab[data-tab="track"]')
        popup.click('#advancedToggle')
        self.assertEqual(popup.evaluate(BEYOND_EDGE), [], 'advanced options open')

    def test_the_popup_keeps_a_margin_under_its_last_line_and_its_tab_labels_inside_their_tabs(self):
        # Regression (review of the screenshots): the bottom padding of the body lies above the content
        # that runs past the body's height limit, so the disclaimer ended flush with the bottom edge
        # of the popup on every pane.
        popup = self.open_popup(405)
        self.addCleanup(popup.close)
        for tab in ('track', 'playlist', 'queue'):
            popup.click('.tab[data-tab="%s"]' % tab)
            layout = popup.evaluate("""() => {
                const footer = document.querySelector('footer');
                const range = document.createRange();
                range.selectNodeContents(footer);
                const last = range.getBoundingClientRect();
                const labels = [...document.querySelectorAll('.tab')].map((button) => {
                    const range = document.createRange();
                    range.selectNodeContents(button);
                    return {tab: button.dataset.tab, inside: range.getBoundingClientRect().right <= button.getBoundingClientRect().right - 4
                            && range.getBoundingClientRect().left >= button.getBoundingClientRect().left + 4};
                });
                return {gap: document.documentElement.scrollHeight - last.bottom - window.scrollY, labels};
            }""")
            self.assertGreaterEqual(layout['gap'], 16, f'{tab} pane: the last line touches the bottom edge: {layout["gap"]}')
            self.assertTrue(all(label['inside'] for label in layout['labels']), f'{tab} pane: a tab label touches the edge of its tab: {layout["labels"]}')

    def test_the_popup_reports_the_helper_it_found(self):
        popup = self.open_popup()
        self.addCleanup(popup.close)
        host = popup.locator('#hostStatus').inner_text()
        online = popup.evaluate("() => document.getElementById('connected').classList.contains('online')")
        track = popup.locator('#enqueueTrack')
        if self.helper == 'absent':
            self.assertIn('setup again to repair it', host)
            self.assertFalse(online, 'the dot must not claim a connection')
            self.assertTrue(track.is_disabled(), 'nothing can be queued without the helper')
        elif self.helper == 'installed':
            self.assertNotIn('repair it', host)
            self.assertTrue(online, host)
        else:
            skip('the helper registered here is neither absent nor current: ' + self.helper)

    def test_every_dashboard_page_opens_and_fits_desktop_half_screen_and_narrow_windows(self):
        # Regression (first browser run with a width check): below 763 px the dashboard was wider
        # than its window, because the navigation strip set the minimum width of the whole page.
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        for width in (1280, 640, 375):
            dash.set_viewport_size({'width': width, 'height': 800})
            for key, title in PAGES.items():
                dash.click('.nav[data-page="%s"]' % key)
                seen = dash.evaluate("""(key) => ({
                    heading: document.getElementById('heading').textContent,
                    shown: [...document.querySelectorAll('.page:not([hidden])')].map((node) => node.id),
                    scroll: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})""", key)
                self.assertEqual(seen['heading'], title, f'{width}px, {key}')
                self.assertEqual(seen['shown'], ['page-' + key], f'{width}px, {key}: exactly one page is visible')
                self.assertLessEqual(seen['scroll'], seen['viewport'], f'{width}px, {key}: the page scrolls sideways')
                self.assertEqual(dash.evaluate(BEYOND_EDGE), [], f'{width}px, {key}: elements laid out beyond the right edge')
                if width in (1280, 375):
                    self.shot(dash, f'dashboard-{key}-{width}')
        # A page opened from a button inside the content keeps its navigation entry in view.
        dash.click('.nav[data-page="overview"]')
        dash.click('#goSettings')
        self.assertEqual(dash.locator('#heading').inner_text(), PAGES['settings'])
        self.assertTrue(dash.evaluate("() => document.querySelector('.nav.active').getBoundingClientRect().right <= document.documentElement.clientWidth"),
                        'the active navigation entry is visible in the narrow strip')

    def test_the_overview_describes_the_format_that_was_saved(self):
        # Regression: the Overview described WAV whatever format the user had chosen.
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        self.addCleanup(dash.evaluate, '() => chrome.storage.local.remove("format")')
        for format, (bits, name) in PROFILES.items():
            dash.evaluate('(format) => chrome.storage.local.set({format})', format)
            dash.reload()
            dash.wait_for_function(DASH_SETTLED, timeout=20000, polling=100)
            shown = [dash.locator('#profileBits').inner_text(), dash.locator('#profileFormat').inner_text()]
            self.assertEqual(shown, [bits, name], f'saved format {format}: the Overview says {shown}')

    def test_changing_the_format_on_the_settings_page_changes_the_overview(self):
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        self.addCleanup(dash.evaluate, '() => chrome.storage.local.remove("format")')
        dash.click('.nav[data-page="settings"]')
        dash.select_option('#format', 'mp3')
        dash.wait_for_function("() => document.getElementById('settingsStatus').textContent === 'Output format saved.'",
                               timeout=10000, polling=100)
        dash.click('.nav[data-page="overview"]')
        self.assertEqual(dash.locator('#profileFormat').inner_text(), PROFILES['mp3'][1])

    def test_the_overview_says_why_it_is_empty_without_the_helper(self):
        if self.helper != 'absent':
            skip('no helper is missing here (' + self.helper + '); the empty-state text is not shown')
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        self.assertIn('Nothing to show while the helper is disconnected', dash.locator('#recent').inner_text())

    def test_overview_health_strip_and_downloads_import_tab(self):
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        # The health strip carries the connection verdict and the job counts.
        self.assertTrue(dash.locator('#ovConnText').inner_text())
        self.assertTrue(dash.locator('#statActive').is_visible())
        # Playlist import lives under Downloads as a tab.
        dash.click('.nav[data-page="downloads"]')
        self.assertEqual(dash.locator('#heading').inner_text(), 'Download queue')
        self.assertTrue(dash.locator('#dlTabQueue').is_visible())
        self.assertFalse(dash.locator('#dlTabImport').is_visible())
        dash.click('#dlTabImportBtn')
        self.assertTrue(dash.locator('#dlTabImport').is_visible())
        self.assertTrue(dash.locator('#playlistUrl').is_visible())
        # A bad playlist link is refused in the page, before any RPC.
        dash.fill('#playlistUrl', 'not a playlist url')
        dash.click('#preview')
        self.assertEqual(dash.locator('#playlistUrl').get_attribute('aria-invalid'), 'true')
        self.assertIn('playlist URL', dash.locator('#importStatus').inner_text())

    def test_diagnostics_names_the_connection_it_found(self):
        dash = self.open_dashboard()
        self.addCleanup(dash.close)
        dash.click('.nav[data-page="diagnostics"]')
        dash.click('#checkDependencies')
        # Connected state: the dashboard appends version and transport ("Connected · v2.7.2 · …"),
        # so match the prefix; a refused connection is exactly "Disconnected". (This used to match
        # the whole text against the two bare words, which cannot ever be true while connected -
        # it only ever passed on a machine without a helper.)
        dash.wait_for_function("() => { const t = document.getElementById('diagnosticConnection').textContent;"
                               " return t.startsWith('Connected') || t === 'Disconnected' || t.startsWith('Incompatible'); }",
                               timeout=60000, polling=100)
        dash.wait_for_timeout(500)
        line, status = dash.evaluate("""() => [document.getElementById('diagnosticConnection').textContent,
                                                 document.getElementById('diagStatus').textContent]""")
        if self.helper == 'absent':
            self.assertEqual(line, 'Disconnected')
            self.assertRegex(status.lower(), r'setup again')
        elif self.helper == 'installed':
            self.assertTrue(line.startswith('Connected'), status)
            self.assertIn('· v', line, status)
            self.assertNotIn('setup again', status.lower())
        else:
            skip('the helper registered here is neither absent nor current: ' + self.helper)

    # ----------------------------------------------------------------------- the page button ----

    def youtube(self):
        page = self.page('youtube')
        page.set_viewport_size({'width': 1280, 'height': 800})
        self.addCleanup(page.close)
        return page

    def test_the_page_button_is_added_to_watch_pages_only(self):
        page = self.youtube()
        page.goto('https://www.youtube.com/watch?v=dQw4w9WgXcQ')
        page.wait_for_selector('#' + BUTTON, timeout=15000)
        page.wait_for_timeout(600)
        style = page.evaluate("() => { const s = getComputedStyle(document.getElementById('%s')); return [s.borderRadius, s.padding]; }" % BUTTON)
        self.assertEqual(page.locator('#' + BUTTON).count(), 1, 'exactly one button')
        self.assertEqual(style, ['22px', '9px 13px'], 'the stylesheet of the extension is applied')
        self.shot(page, 'youtube-button')
        page.goto('https://www.youtube.com/')
        page.wait_for_timeout(1500)
        self.assertEqual(page.locator('#' + BUTTON).count(), 0, 'the home page has no button')
        page.evaluate("() => { history.pushState({}, '', '/watch?v=abcdefghij7'); dispatchEvent(new PopStateEvent('popstate')); }")
        page.wait_for_selector('#' + BUTTON, timeout=8000)
        self.assertEqual(page.locator('#' + BUTTON).count(), 1, 'a single-page navigation to a watch page adds it')
        page.evaluate("() => { history.pushState({}, '', '/results?search_query=x'); dispatchEvent(new PopStateEvent('popstate')); }")
        page.wait_for_function("() => !document.getElementById('%s')" % BUTTON, timeout=8000, polling=100)
        self.assertEqual(page.locator('#' + BUTTON).count(), 0, 'a single-page navigation away removes it')
        page.goto('https://www.youtube.com/watch?v=short')
        page.wait_for_timeout(1500)
        self.assertEqual(page.locator('#' + BUTTON).count(), 0, 'a malformed video id gets no button')
        page.goto('https://www.youtube.com/shorts/dQw4w9WgXcQ')
        page.wait_for_selector('#' + BUTTON, timeout=8000)
        self.assertEqual(page.locator('#' + BUTTON).count(), 1, 'a Shorts page gets the button')

    def test_the_music_button_floats_above_the_player_bar_and_leaves_the_volume_slider_alone(self):
        # Regression (real YouTube Music, measured live): the button appended into
        # .right-controls crushed #volume-slider from 100px to 32px and forced its value to 0,
        # with .middle-controls covering its centre. The button must live in a shadow host fixed
        # above the bar, take no pointer events itself, and leave the slider's box untouched.
        page = self.youtube()
        page.goto('https://music.youtube.com/watch?v=dQw4w9WgXcQ')
        page.wait_for_selector('#' + MUSIC_HOST, timeout=15000)
        page.wait_for_timeout(600)
        state = page.evaluate("""([hostId, btnId]) => {
            const hostEl = document.getElementById(hostId);
            const btn = hostEl?.shadowRoot?.getElementById(btnId);
            const vol = document.getElementById('volume-slider');
            const bar = document.querySelector('ytmusic-player-bar');
            const cs = (e) => e ? getComputedStyle(e) : null;
            return {
                hostParentIsBody: hostEl?.parentElement === document.body,
                hostInPlayerBar: !!(hostEl && bar?.contains(hostEl)),
                hostPosition: cs(hostEl)?.position,
                hostPointerEvents: cs(hostEl)?.pointerEvents,
                btnPointerEvents: cs(btn)?.pointerEvents,
                btnText: btn?.textContent,
                volWidth: vol?.getBoundingClientRect().width,
                volValue: vol?.getAttribute('aria-valuenow'),
            };
        }""", [MUSIC_HOST, BUTTON])
        self.assertTrue(state['hostParentIsBody'], 'the Music host hangs off the body')
        self.assertFalse(state['hostInPlayerBar'], 'the host is outside the player bar cluster')
        self.assertEqual(state['hostPosition'], 'fixed')
        self.assertEqual(state['hostPointerEvents'], 'none', 'the host itself never intercepts page clicks')
        # Inside the shadow root the page stylesheet cannot reach; the button itself must be clickable.
        self.assertEqual(state['btnText'], '↓ Save')
        self.assertEqual(state['btnPointerEvents'], 'auto', 'only the button captures clicks')
        self.assertEqual(state['volWidth'], 100, 'the volume slider kept its width')
        self.assertEqual(state['volValue'], '100', 'the volume slider kept its value')
        # The button's box must not overlap the slider's box — overlap was the live failure.
        boxes = page.evaluate("""([hostId, btnId]) => {
            const b = document.getElementById(hostId)?.shadowRoot?.getElementById(btnId)?.getBoundingClientRect();
            const v = document.getElementById('volume-slider')?.getBoundingClientRect();
            return {btn: {x: b.x, y: b.y, right: b.right, bottom: b.bottom}, vol: {x: v.x, y: v.y, right: v.right, bottom: v.bottom}};
        }""", [MUSIC_HOST, BUTTON])
        overlap = not (boxes['btn']['right'] <= boxes['vol']['x'] or boxes['vol']['right'] <= boxes['btn']['x'] or
                       boxes['btn']['bottom'] <= boxes['vol']['y'] or boxes['vol']['bottom'] <= boxes['btn']['y'])
        self.assertFalse(overlap, f"the button box overlaps the volume slider: {boxes}")
        # A real click through the shadow host reaches the handler — only where clicking cannot
        # enqueue a real job (no helper on this machine; the www click test skips the same way).
        if self.helper == 'absent':
            page.locator('#' + BUTTON).click(timeout=10000)
            page.wait_for_function(
                "() => document.getElementById('%s')?.shadowRoot?.getElementById('%s')?.textContent !== '↓ Save'" % (MUSIC_HOST, BUTTON),
                timeout=10000, polling=100)

    def test_a_click_without_a_helper_is_reported_as_not_queued(self):
        # Regression (first real-browser run): the button said "The helper disconnected before
        # confirming this action. Check the queue before trying again." although the browser had
        # never started the helper and the request had provably not been sent.
        if self.helper != 'absent':
            skip('a helper is installed here (' + self.helper + '); the click would add a job to the real queue')
        page = self.youtube()
        page.goto('https://www.youtube.com/watch?v=dQw4w9WgXcQ')
        page.wait_for_selector('#' + BUTTON, timeout=15000)
        reset = "() => document.getElementById('%s').textContent === '↓ Save' && !document.getElementById('%s').disabled" % (BUTTON, BUTTON)
        page.click('#' + BUTTON)
        # No helper ever answers, so the request provably never arrived: the button must
        # report not-sent (repair hint in the title, short reason on its face), never the
        # unknown-outcome wording. Bounded replays run to the 45 s deadline, and a slow
        # attempt can add its own 20 s send timeout on top. Poll frequently (the error face
        # dwells only ~12 s before resetting) while poking the service worker: left alone
        # it can idle-terminate during the long retry pauses (observed on CI runners),
        # which would orphan the click's pending promise forever. Capture face AND title
        # at the first error sighting; the exact short reason is content.js's mapping,
        # covered by the JS suites — here the semantics (title) are what is pinned.
        deadline = time.time() + 180
        face = title = ''
        polls = 0
        while time.time() < deadline:
            face = page.locator('#' + BUTTON).inner_text()
            if face.startswith('! Error'):
                title = page.get_attribute('#' + BUTTON, 'title')
                break
            polls += 1
            if polls % 10 == 0:
                for worker in page.context.service_workers:
                    if worker.url.startswith(self.base):
                        try:
                            worker.evaluate('() => 1')
                        except Exception:
                            pass
                        break
            page.wait_for_timeout(500)
        self.assertTrue(face.startswith('! Error'), 'the button shows an error after bounded replays')
        self.assertIn('setup again to repair it', title)
        self.assertNotIn('before confirming', title, 'a request that was never sent has no unknown outcome')
        # An error result dwells on the button for 12 s before resetting (content.js).
        page.wait_for_function(reset, timeout=20000, polling=100)

    def test_zz_nothing_logged_an_error_a_warning_or_an_exception(self):
        # Runs last (hence the name): it reports what the worker and every page of the suite said.
        self.assertEqual(self.events, [])

    def test_zzzz_browser_restart_recovers_service_worker(self):
        # Phase 3 real lifecycle: full browser shutdown + relaunch on the SAME profile.
        # The service worker must re-register and extension RPCs must be answered again
        # (a graceful "helper unavailable" error reply still proves a live SW; on a
        # machine with the helper installed this is a real health reply).
        options = {'headless': True}
        if os.environ.get('BMD_TEST_CHROMIUM'):
            options['executable_path'] = os.environ['BMD_TEST_CHROMIUM']
        else:
            options['channel'] = 'chromium'
        self.context.close()
        self.context = self.manager.chromium.launch_persistent_context(
            str(self.folder / 'profile'), viewport={'width': 1280, 'height': 800}, **options,
            args=['--disable-extensions-except=' + str(self.extension), '--load-extension=' + str(self.extension),
                  '--disable-dev-shm-usage', '--disable-crash-reporter'])
        self.context.on('serviceworker', lambda worker: self.watch(worker, 'service worker'))
        try:
            self.context.wait_for_event('serviceworker', timeout=10000)
        except Exception:
            pass   # may already have registered before the wait
        self.assertTrue(any(w.url.startswith(self.base) for w in self.context.service_workers),
                        'service worker re-registered after browser restart')
        # The relaunched browser may still be finishing its profile unlock; creating the
        # first page can race it, so retry briefly before falling back to the initial page.
        popup = None
        for _attempt in range(5):
            try:
                popup = self.page('popup')
                break
            except Exception:
                time.sleep(1)
        if popup is None:
            popup = self.context.pages[0]
            self.watch(popup, 'popup')
        popup.set_viewport_size({'width': 420, 'height': 640})
        popup.goto(self.base + 'popup.html')
        popup.wait_for_function(HOST_SETTLED, timeout=20000, polling=100)
        reply = popup.evaluate("""async () => {
            try { return await chrome.runtime.sendMessage({type: 'BMD_RPC', method: 'health', params: {}}); }
            catch (error) { return {error: String(error)}; }
        }""")
        self.assertIsInstance(reply, dict)
        self.assertTrue('ok' in reply or 'error' in reply, reply)
        popup.close()


if __name__ == '__main__':
    unittest.main()
