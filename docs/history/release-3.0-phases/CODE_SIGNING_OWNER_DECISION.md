# Code-Signing Owner Decision — RC-06

Status: **DECIDED 2026-12-13 — Option B (unsigned, explicitly accepted)** via
the Phase 5.2 owner questionnaire (see "Record of owner answers" below).
This header was corrected in Phase 5.2A (review W-4). No certificate was
bought, generated, accessed, or used, and nothing was signed.

## Current state (verified)

- The build never signs: `scripts/build_release.py` hard-codes
  `signed: False` at both the top level and per-installer in `release.json`,
  and flags an already-signed PE as a build problem ("the file is signed; a
  fresh build is not (signing is the last step)" — `installer_problems`;
  the launcher-image check in `payload_container.build` is the related
  guard). No certificate, signtool invocation, or timestamp configuration
  exists in CI or scripts.
- Signing the finished `BraveMusicDownloader-Setup.exe` afterwards is the
  documented maintainer step (`README.md` Releasing, `DEVELOPMENT.md`):
  `signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256 …`, verify with
  `signtool verify /pa`, then **regenerate `SHA256SUMS.txt`** (signing
  changes the bytes) **and update `release.json`** (`signed` +
  `signature_note` + hashes) — a manual step with drift risk if skipped.
- The payload container survives signing by design: the footer is located
  through the PE certificate table with ≤7-byte pad tolerance (tested,
  including signed-padding cases), so Authenticode signing does not break
  the installer.
- Only the Setup executable is signable/relevant. The extension zip is not
  Authenticode-signable (browser-loaded unpacked; its integrity anchor is
  the release-page checksum).
- Unsigned state is disclosed everywhere it matters: `release.json`
  (`signed:false`), `RELEASE_NOTES.md`, `SECURITY.md`, README SmartScreen
  guidance ("More info → Run anyway" after SHA-256 comparison).

## Option A — Signed distribution

Requirements before any signed publication:

1. Owner-approved code-signing certificate (OV or EV; EV additionally
   removes most SmartScreen reputation ramp-up) held under controlled,
   documented key custody — never in the repo (`.gitignore` already
   excludes `*.pfx/*.key/*.pem`).
2. Controlled signing environment + approved procedure (who signs, from
   which machine/account, dual control if the cert requires it).
3. RFC 3161 timestamping (`/tr … /td SHA256`) so signatures stay valid
   after certificate expiry.
4. Post-signing verification recorded: `signtool verify /pa` output,
   certificate subject/issuer/thumbprint, timestamp authority.
5. Regenerated `SHA256SUMS.txt`, updated `release.json`
   (`signed:true` at the top level **and** per-installer, `signature_note`,
   new hashes), updated release manifest.
6. Reproducibility restated: signed artifacts will differ from the
   unsigned diagnostic builds (signature block + timestamp), and repeated
   signings differ from each other — the unsigned byte-identical property
   applies only pre-signing.

## Option B — Unsigned distribution

Requirements:

1. Explicit owner acceptance recorded below (a missing certificate is not
   implicit approval).
2. Confirmation that the intended distribution channel/policy permits
   unsigned executables.
3. Keep the existing accurate disclosure (release notes, SECURITY.md,
   README): unsigned, verify SHA-256 from the release page over its own
   TLS channel, SmartScreen "More info → Run anyway" steps.
4. Accept user-trust friction: SmartScreen warnings for every download
   until/unless reputation accrues; no Authenticode identity to audit.

## Decision (owner completes)

- [ ] **Option A — sign.** Certificate/procedure owner: ____________
      Timestamp authority: ____________  Date: ____________
- [x] **Option B — unsigned accepted.** Rationale: explicit owner acceptance
      of unsigned distribution for 2.7.2 (owner questionnaire, Phase 5.2).
      Date: 2026-12-13 (repository owner, account `SeksiabiSimmu`)
- [ ] Defer decision (RC-06 remains DECISION REQUIRED; publication blocked)

RC-06 status on this decision: **VERIFIED CLOSED** via Option B (subject to
independent verification in the Phase 5.2 review; see the register's status
log). The artifacts remain unsigned; disclosures stay as documented.

### Record of owner answers (verbatim, Phase 5.2 questionnaire, 2026-12-13)

> **Q (RC-06):** "Which code-signing path do you choose for the 2.7.2
> release?"
> **Selected answer:** "Option B — Unsigned, explicitly accepted" —
> *"You accept unsigned distribution with SmartScreen friction; existing
> disclosures stay accurate."*

Provenance note (review W-3): Option B's requirement 2 (distribution policy
permits unsigned) was not separately affirmed in the recorded answer text;
this record captures exactly what was selected and presented, no more.
Requirement 3 (accurate user-facing disclosure) is satisfied by the
existing texts as reviewed in Phase 5.2A.
