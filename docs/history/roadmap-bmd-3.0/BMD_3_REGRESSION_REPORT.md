# BMD 3.0 — Regression Report (Prompt 11)

Baseline: shipped 2.7.2 behaviour (download pipeline, queue semantics, settings keys, DB history, music files). Method: full local suites at 3.0.0 + targeted preservation assertions.

## Results

- **Python combined (270 tests):** `test_app` (155, incl. store/engine/host) + library/protocol/media/intelligence/studio/ai/hardening/quality/paths — **all OK**.
- **Installer:** `test_installer` (97) + `test_setup_flow`/`test_manage` (54) — **all OK** at version 3.0.0 (version assertions now compare against the live `VERSION`).
- **JS:** **203/203** (background/popup/dashboard/content/shared/poller/audio suites).
- **Detector preservation:** `audio_core.py` has an empty git diff across the whole 3.0 programme; detector suites (`test_detection`, `test_bpm_e1_candidate`, `test_key_experiment`, beat/timbre) green — 82 tests, 5 ffmpeg-environment skips.
- **Browser E2E:** 14 ok / 4 helper-state skips / 0 fail in both Chromium and Brave (see compatibility report).

## Preservation checks (explicit)

- **Download history/settings:** schema migrations v1→v5 are additive with verified backups; migration tests assert jobs/library/settings rows survive and second-open is a no-op. Existing settings keys keep names/defaults (incl. MusicBrainz opt-in default).
- **Music files:** every mutation path (retag/process/rename/remove-from-library) asserts originals preserved or backup-restorable; `library.remove` never deletes files; convert never overwrites.
- **Protocol compatibility:** v1 clients against the v2 host get byte-compatible answers (no-range ⇒ protocol 1); the 3.0 extension against a 2.7.2 host reports *incompatible* with a repair hint instead of failing per-call (observed live in Chromium/Brave runs against this machine's installed 2.7.2 helper).
- **Known pre-existing local failure:** one fast-tier golden assertion (`key-ext-ambiguous-C-Am`, Prompt 1 finding) still fails **locally** under the non-pinned interpreter (280-test fast run: 1 failure, 6 skipped — identical signature to the Prompt 1 baseline, untouched by 3.0 changes). Must be confirmed in the pinned CI environment before release; classified Medium (B-03), not a 3.0 regression.

## Verdict

No regressions against 2.7.2 behaviour were introduced by Prompts 4–11 beyond intentional, documented contract evolution (protocol 2 negotiation, schema v5, kind-labelled jobs, host-gate tightening) — each with compatibility handling and tests.
