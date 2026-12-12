# BMD Phase 21 Report — Cross-Browser Validation, Decode-Span Migration Audit & Human Evaluation Activation

*Validation and release-readiness phase. Cross-browser decode measured
(Chromium + Firefox; WebKit blocked at API level), the Phase 20 production
truncation fix quantified on all 200 tracks, release documentation updated,
and the human campaign made executable-by-handoff. Human labels remain
0/200 — accuracy remains unvalidated. No detector policy changed; no commits.*

## Initial state

HEAD `9416491`; Stage 6–20 tree intact. Verified fresh: cap fix present
(`_BINARY_TAIL_BYTES` derived), preview ships unchecked/disabled, worker
contracts v1/v2/v3 coexist, golden 64 cases, progress 0/200. Recorded in
`evaluations/phase21/initial-state.md`. Serena (HTTP MCP: decode/facade
references) and Context7 (MDN Web Audio/Worker) used; Sentry/GitHub not
applicable; Playwright Chromium + locally installed Firefox/WebKit used.

## WP1 — Cross-browser parity (30 tracks, Phase 19 harness path)

`evaluations/phase21/cross-browser-matrix.json` (+ report, catalog):

| Engine | Decode | Downstream window-BPM agreement vs Python |
|---|---|---|
| Chromium 159.0.8154.6 (Playwright) | 30/30, 48 kHz stereo, 120 s | 24/30 (reproduces Phase 20 Exp B offline number) |
| Firefox 162.0 | 30/30, identical format | **28/30** |
| WebKit 27.2 (Playwright build) | **unavailable** — no `OfflineAudioContext` (probe-verified) | — |
| Safari (actual) | not tested (no Safari available) — no claim made | — |

Input/decode, preprocessing, and decision parity are reported separately in
the matrix; Firefox's chain lands closer to ffmpeg decisions than
Chromium's Offline render on this subset. Key cross-browser decisions were
not in this harness's scope (decode + window BPM) — stated, not assumed.

## WP2 — Decode-span migration audit (200 tracks)

`evaluations/phase21/decode-span-migration.json` (+ report). Old behaviour
simulated exactly (tail 400,000 samples of the corrected segment); detector
code identical both sides:

- Span-affected: **200/200** tracks (all corpus previews take decode_mono).
- BPM changed **49/200**; key changed **93/200**; E1 flips **19**.
- Refusals: BPM gained 4 / lost 0; key gained 32 / lost 28.
- Examples: 997069 F→C (same BPM); 6235742 280→140; 5622199 130→109 with E1
  newly applying + key gained; 4510650 key gained.
- No unexpected regressions: every difference traces to changed audio span.
  Whether opening-span analysis is *more accurate* is precisely what the
  pending human labels must answer — not assumed here.

## WP3 — Release documentation & preview safety

- `CHANGELOG.md` Unreleased: truncation fix (cause, corrected span, expected
  tag differences 49/93/19, no threshold changes, validation pending) and
  the experimental browser preview entry. Version headings untouched
  (release-version consistency preserved).
- Verified in Chromium + unit pins: preview disabled by default (checkbox
  unchecked, controls hidden, run disabled), results labelled experimental,
  preview cannot write tags (no storage path exists in the preview code —
  Worker result renders as text only), unchecking hides controls and
  restores prior behaviour, worker errors surface as labelled failures.
  Native-only workflows unchanged (popup tests 33/33).

## WP4 — Human campaign readiness

Delivered: `human-campaign-readiness.md`, `coordinator-checklist.md`
(gate-by-gate with exact commands), `recruitment-status-template.md`
(empty, pseudonym-only). Verified: corpus integrity, two-pass calibration
tooling, ingest/backup, pilot gate — all current. **Recruitment status:
materials ready, 0 people recruited; sending briefs requires a human
coordinator (external blocker, named).** Calibration 0, pilot 0/10,
main 0/400, adjudications 0 — accurately reported, nothing simulated.

## WP5 — Fixture expansion decision

No new golden fixtures added this phase: cross-browser findings are
engine-level measurements (not reproducible detector edge cases), and the
span audit's cases are span effects already covered by the migration
report. Existing 64 fixtures untouched (regeneration pin green). New
fixtures should follow the generator-only rule when a *generalizable*
detector edge is demonstrated (e.g. the Phase 19 swing→270 case is already
recorded there).

## WP6 — Performance & resources

Browser bench (Phase 20/21 runs): fetch ~15 ms, decode ~305–477 ms,
preprocess ~250–454 ms, BPM ~44 ms, key ~83 ms per track (Chromium).
Firefox harness completed 30 tracks within the same run window without
error. Worker lifecycle (create/terminate per E2E run, repeated jobs in
lifecycle tests) shows no retained-state growth in tests; background-tab
throttling and large-file pressure remain unmeasured (headless limits) —
recorded as open risks, not optimised against.

## WP7 — Architecture & compatibility review

Serena-verified boundaries unchanged: facade consumer only in `helper.py`,
decode only via `decode_segments`. Extension audio files are hardlinks to
the tested `tests/js/` sources; new drift test byte-compares them so a
future copy/replace cannot silently diverge. Worker v1/v2/v3 compatibility
retained and tested; no contract removal without evidence (none proposed).
No broad refactoring done or needed.

## Tests (WP8)

- `test_phase21.py` 4 OK: span-migration counts pin (49/93/19), cross-browser
  matrix pin (Chromium 24, Firefox 28, WebKit unavailable), extension drift
  byte-equality, preview default-off pin.
- Full Python suite: **569 OK (15 skipped)** (565 + 4). Full JS suite:
  **159/159 pass**. Extension gate clean. Skips are pre-existing
  environment-tooling skips, unchanged in character.
- Extension gate (`check_extension.py`): clean (Phase 20).

## Production behaviour changes

One, inherited from Phase 20 and documented above: the binary-cap fix
changes which audio span short-track analysis hears (opening 120 s windowed
vs last 50 s). No detector threshold/policy/E1/EDMA changes in Phase 21.

## Remaining risks & readiness (kept separate, per instructions)

- **Continued internal development:** ready — suites green, parity harnesses reproducible.
- **Controlled experimental preview:** ready as-is — off by default, labelled,
  rollback-tested; Chromium-proven, Firefox decode measured (decision parity
  via Offline path 28/30 on the harness subset).
- **Broader extension distribution:** NOT yet — WebKit/Safari unmeasured,
  cross-browser decode variance characterised but not eliminated, and the
  span-fix tag churn (49 BPM / 93 key / 200) needs release-note care
  (done in CHANGELOG) plus ideally the human-labelled spot-check first.
- **Human accuracy evaluation:** blocked on recruiting annotators (WP4).

**Phase 22 recommendation:** (1) human coordinator sends RECRUITMENT briefs —
the standing blocker; (2) cross-browser decode spot-checks on Safari/Firefox
hardware where available, reusing the WP1 harness; (3) with labels, score
span-fix impact and swr-match preview accuracy before any distribution step.
