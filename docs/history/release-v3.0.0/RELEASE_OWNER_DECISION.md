# BMD 3.0.0 — Release Owner Decision Record

**Date:** 2026-12-13
**Accountable owner:** Repository owner, `SeksiabiSimmu` (BMD project)
**Authorization:** The owner's explicit instruction to complete final reconciliation and publish BMD 3.0.0
(directive "BMD 3.0.0 — Final Post-Polish Reconciliation, Release Validation & GitHub Publication", 2026-12-13).
No handwritten signature or external legal reviewer is fabricated in this record. This decision authorizes
non-legal release-risk acceptance only; where a risk is legal in nature it is recorded as **not legally
confirmed**, never as clearance.

| Risk | Evidence (2026-12-13) | Disposition |
|---|---|---|
| **R-1 — Clean-machine installation unverified** | No disposable VM/Sandbox is available in the execution environment (`WindowsSandbox.exe` absent; enabling Windows features is prohibited by the directive). Engine-level evidence is green: standard-tier installer/setup/manage suites pass in the pinned environment (383 tests incl. `test_installer`, `test_setup_flow`, `test_manage`); releases are additionally gate-checked (`build_release.py --gate-only --require-pinned` pass) and the built setup is self-tested at build time (see Publication Report). | **ACCEPTED by owner override** (RC-01), recorded honestly: no clean-Windows install/upgrade/uninstall is claimed as executed. Execution package remains owed post-release. |
| **R-2 — FFmpeg GPLv3 legal particulars** | Independent licensing review (researcher agent, 2026-12-13): BMD never bundles or distributes the FFmpeg binary — `Setup.exe` payload refuses `.exe` files (`build_release.py`); the release assets contain no FFmpeg bytes. At install time the user's machine downloads the pinned Gyan 9.1 essentials archive verbatim from the publisher and SHA-256-verifies it (`tools.lock.json`, `installer_core.py`, `Setup.ps1` redirect revalidation). The full GPLv3 text and the builder README (naming upstream commit `74e4393595`, independently re-verified live against the Gyan 9.1 release page) are installed alongside the binaries. `FFmpeg-SOURCE-OFFER.txt` was strengthened for 3.0.0: explicit no-charge availability, ≥3-year §6(b) written offer via the project repository, §6(d) directions, bundled-library sources note. Remaining gap: **no qualified legal confirmation is on record** (RC-05 particulars: reviewer identity/date/scope/conclusion). | **Posture strengthened and documented; formal legal confirmation NOT recorded and NOT claimed.** Owner accepts proceeding on the documented verbatim-download + source-offer posture with release-notes disclosure. This is a risk acceptance, not a legal clearance. |
| **R-3 — Remote CI not executed** | Required CI must run green on the exact tagged commit before tagging: PR fast/standard/security tiers, then full tier on `main` push after merge (and workflow-dispatch where applicable). Run IDs recorded in `PUBLICATION_REPORT.md`. | **Resolution required before publication** — publication proceeds only if all required jobs conclude successfully; skipped/cancelled ≠ pass. |
| **R-4 — Golden-test discrepancy (`key-ext-ambiguous-C-Am`)** | Resolved in the pinned environment (Python 3.12.10 + NumPy 2.5.5, `requirements-dev.txt`): fast tier **288 tests OK**, including the golden-shape/regeneration suites (`test_phase14`, `test_phase19`) that consume `key-ext-ambiguous-C-Am`; no golden expectation was modified. Remote CI confirmation still required. | **RESOLVED locally (pinned); CI confirmation pending at merge.** |
| **R-5 — Side Panel absent** | No Side Panel permission, key, or code exists in 3.0.0 (verified). Dashboard is the primary UI; release notes disclose this. Player persistence requires an open dashboard tab. | **ACCEPTED product-scope decision**, documented publicly. |
| **R-6 — Unsigned installer** | Artifacts are `NotSigned` (`signed:false` in `release.json`), per prior Option B decision (RC-06). README/SECURITY/release notes disclose checksum verification (SHA256SUMS.txt) and SmartScreen "More info → Run anyway" guidance. No signing is claimed. | **ACCEPTED (Option B retained)**. |

## Additional accepted residuals (documented in the defect register; no critical/high open)

- DNS-rebinding TOCTOU residual on artwork URL fetch (bounded by HTTPS-only + redirect allowlist + size/JPEG checks).
- Same-user local filesystem races (accepted; `bmdfs` boundaries intact).
- Plaintext AI provider key at rest in the user profile (write-only via API; never logged/returned).
- Player single-owner race window (partially mitigated by the polish lease check; no audible dual-stream test).
- Fingerprint heuristic false positives (suggestion-only; no destructive auto-action).
- Bounded threaded lane (ffmpeg concurrency ≤ 4 enforced by semaphore).

## Decision

**Publication of BMD 3.0.0 (`v3.0.0` annotated tag on the CI-green `main` commit) is authorized** under the
dispositions above, provided every mandatory technical, CI, and artifact gate passes on the exact tagged
commit. If any mandatory gate fails, publication stops and this record does not override the failure.

| Role | Recorded by | Date |
|---|---|---|
| Release Owner (accepts R-1, R-2 posture, R-5, R-6; requires R-3/R-4 closure evidence) | Repository owner `SeksiabiSimmu`, via explicit publication instruction | 2026-12-13 |
| Independent Release Auditor | See `FINAL_RELEASE_AUDIT.md` (§10, 2026-12-13) + final addendum | 2026-12-13 |
