# Browser Test Instructions — run the Phase 19/20 harness anywhere (WP3)

*Same inputs, same comparisons. Results go to machine-readable JSON per
engine; do not edit expected values.*

## Setup (any OS with Node ≥18 + Python 3.12 venv)

1. Serve the workspace root (parent of `BMD-main-final`):
   `python -m http.server 8739 --bind 127.0.0.1` from that directory.
2. Install browsers: `npx playwright install chromium firefox webkit`
   (Safari: use a real Mac instead — step 5).
3. Python reference (once, if `evaluations/phase19/browser_ref.json` is stale):
   `python scripts/phase20_reference.py --n 30`

## Chromium / Firefox / WebKit via Playwright

Run the cross-browser runner used in Phase 21 (adjust engine list):
open `evaluations/phase19/decode-harness.html`, wait for
`window.__decodeResults`, export JSON. Compare with
`scripts/phase21_crossbrowser.py` logic (decode stats vs Python reference;
downstream window-BPM vs `python_first30_window_bpm`).

Record per engine: browser + version, engine, OS, decoded
rate/channels/duration/counts, decode/render latency, downstream agreement,
and any API absences (e.g. missing `OfflineAudioContext`).

## Actual Safari (macOS only)

1. Serve the same workspace root over http://127.0.0.1 (Safari allows
   localhost; for LAN use, HTTPS required for Web Audio — use a local cert).
2. Open `/BMD-main-final/evaluations/phase20/bench200.html` (or decode
   harness), allow audio autoplay policies as prompted.
3. Record Safari/macOS versions + `navigator.userAgent`, decoded
   rate/channels/duration, and export `window.__benchResults`/
   `__decodeResults` exactly as the Chromium runs do.
4. Label every result **Safari (actual)** — never merge with WebKit numbers.

## Failure handling to record

Decode errors per track (codec unsupported), missing APIs, sample-count
diffs >0, downstream flips vs the Python reference. A browser that cannot
decode a format fails honestly — record it; do not substitute another
engine's result.
