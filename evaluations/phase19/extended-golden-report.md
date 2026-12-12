# Extended Golden Report (Phase 19 WP5)

*Machine-readable: `extended-golden-report.json`. Generation truth is what was
constructed; Python outputs are recorded behaviour; JS parity (JS == Python
on every case, incl. new ones) is pinned by `tests/js/audio_core_portable.test.js`.
Divergences below are detector-vs-generation, preserved as-is — expected
values were never rewritten to make the detector pass. Old 52 cases are
byte-identical after regeneration (verified by diff).*

## New BPM cases (7)

| Case | Generation | Python got | Match |
|---|---|---|---|
| drift 118→122 over 30 s | 120 | 120 | ✓ |
| abrupt change 120→140 | 120_to_140 | 140 | — (second section wins) |
| competing sections 120+60 | 120_and_60 | 120 | — (first section wins) |
| swung hip-hop 90 (swing 0.3) | 90 | **270** | ✗ triple-time read |
| 10 s silence intro → 128 | 128 | 128 | ✓ |
| transient-heavy 128 | 128 | 128 | ✓ |
| very short 0.5 s | 120 | None | ✗ honest refusal |

## New key cases (5)

| Case | Generation | Fallback | Production (HPCP) |
|---|---|---|---|
| D dorian melody + pedal | D dorian | Dm | None (refused) |
| C/Am alternating ambiguity | ambiguous | Am | None (refused) |
| weak melody C | C | C | None (refused) |
| low-frequency C | C | C | None (refused) |
| modulation C→G | C-or-G | None | G |

Notes: modal material has no production representation (forced major/minor
or refusal — by design). The swung-hiphop 270 reading is a genuine detector
limitation recorded for Phase 20+ investigation, not a fixture error.
Non-finite/malformed inputs cannot exist in 16-bit WAV fixtures; they are
covered at API level by the Phase 12/18 refusal unit tests in both runtimes.
