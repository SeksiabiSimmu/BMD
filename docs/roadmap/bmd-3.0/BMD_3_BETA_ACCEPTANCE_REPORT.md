# BMD 3.0 — Beta Acceptance Report (Prompt 11)

**Recommendation: ACCEPT for beta** (internal/external testers on disposable or secondary profiles), with the conditions below. Public release is **not** yet supported by evidence.

## Evidence summary

- **Browser:** 14 pass / 4 helper-state skips / 0 fail in **both** Chromium and actual Brave, all 8 dashboard pages at 3 widths, SW restart recovery, zero console errors. The 3.0 extension correctly identifies this machine's installed 2.7.2 host as incompatible (protocol 1) with a repair path — mixed-version behaviour verified live, not assumed.
- **Code suites:** Python 270 + installer 97 + setup/manage 54 (all OK) · JS 203/203 · detector suites preserved (audio_core diff empty) · release gates pass at **3.0.0**.
- **Installer:** real 3.0.0 build produced with hash-verified Zig 0.14.1 (+pinned tools from cache): `/SELFTEST` passes (rc=0), `/EXTRACT` payload inspected (new modules ship, research modules excluded), SHA256SUMS match.
- **Failure modes:** DB-lock ride-out, corrupt-media analysis without fabrication, missing-tool cleanliness, cancel-mid-process original preservation, host-kill during streaming — all green, plus the Prompt 10 defect set closed and retested.

## Conditions before public release (not beta blockers)

1. **B-02 / RC-01:** execute the clean-VM package (GUI + silent install, upgrade from 2.7.2, uninstall, shortcuts/ARP/registry) on disposable Windows; record FFmpeg GPL particulars (RC-05) or an explicit renewed owner decision.
2. **B-03:** confirm the one local fast-tier golden failure in the pinned CI environment (expected environment artefact — Python 3.12.16/no-NumPy locally vs pinned 3.12.10 + NumPy in CI — but must be *seen* green there).
3. **B-05/B-06:** one manual Brave listen-through with the 3.0 host installed (player audibility + happy-path extension↔host in a real profile).
4. Rebuild `dist/` from a clean tree at tag time; sign or formally re-accept unsigned (RC-06 posture unchanged).

## Accepted for beta

Side Panel absence (B-04), player single-owner model limits, fingerprint heuristic labelling, AI-provider trust placed in the user's chosen endpoint (off by default). None of these can corrupt data or block core download/library/player paths, which are green across every suite we can run without touching the user's real profile.
