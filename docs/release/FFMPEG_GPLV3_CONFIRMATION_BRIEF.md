# FFmpeg GPLv3 Confirmation Brief — RC-05 (legal/maintainer decision required)

**This brief is engineering evidence, not legal advice, and claims no
compliance conclusion.** Status: **LEGAL REVIEW REQUIRED** until the
maintainer/legal reviewer records a decision (§10).

## 1. What is distributed

`ffmpeg.exe` and `ffprobe.exe` only (no `ffplay.exe`), copied verbatim from
the publisher's archive at install time — BMD does not link FFmpeg; it runs
the binaries as separate subprocesses for decode/encode/probe.

## 2. Exact build

GyanD `ffmpeg-9.1-essentials_build.zip` (essentials build, x86_64 static).
Pinned in `tools.lock.json`: version `9.1`, SHA-256
`b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd`
(re-verified in Phase 5.1 against the archived download — matches).

## 3. Origin

`https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip`
(the URL setup downloads from; hash-pinned, HTTPS-only with per-redirect
revalidation, verified before use).

## 4. License

GPLv3 — publisher README line 5: `License: GPL v3`; the archive's `LICENSE`
is the full GNU GPL v3 text (35,147 bytes, inspected Phase 5.1). The
essentials configuration enables GPL libraries (README lists e.g.
`libx264`, `libx265`, `libvpx`, `libmp3lame`, `libopenjpeg`), which is why
the build as a whole is GPLv3 rather than LGPL.

## 5. Build configuration effect

The publisher README prints the full `release-essentials` configuration
(architecture, enabled libraries) and names the exact source commit
(§6). The README itself publishes no Gyan-specific patches or build scripts
(grep-clean in the inspected copy; nothing in the reviewed evidence speaks
to material published elsewhere) — whether the named upstream commit alone
is the complete Corresponding Source for this binary (vs. including
bundled-library sources) is one of the open questions in §10.

## 6. Corresponding source availability

- FFmpeg commit named by the builder:
  `https://github.com/FFmpeg/FFmpeg/commit/74e4393595`
  (README line 7, verified Phase 5.1 from the hash-pinned archive).
- FFmpeg source downloads: `https://ffmpeg.org/download.html`.
- Builder release page (configuration + library versions):
  `https://github.com/GyanD/codexffmpeg/releases/tag/9.1`.

## 7. How the source offer is presented

Setup installs, next to the binaries under `tools/licenses/`, four documents
from two different origins:

- **Payload-borne (ship in BMD's `Application.zip`)**:
  `THIRD-PARTY-NOTICES.txt` (component inventory) and
  `FFmpeg-SOURCE-OFFER.txt` (BMD-authored directions naming the commit URL,
  ffmpeg.org, and the Gyan page). Both are gated by
  `build_release.check_content` (the build refuses to ship without them) and
  were verified present in the built candidate by container parse.
- **Installed by setup from the pinned tool archive** (not payload entries):
  `FFmpeg-LICENSE.txt` (full GPLv3) and `FFmpeg-README.txt` (builder README
  with the commit URL), via the `tools.lock.json` `pick`/`provides` lists —
  absent from `Application.zip` by design (verified by container parse).

## 8. Included in the actual distribution?

Yes, by the two mechanisms above: the two BMD-authored documents ship inside
the candidate payload; the GPL text and builder README arrive with the
hash-pinned FFmpeg archive at install time and land beside the binaries.
(Phase 5.1 review correction F-1: an earlier draft of this brief described
all four as payload entries — they are not.)

## 9. Obligations that may apply to this distribution model

GPLv3 §6 (text inspected in the shipped LICENSE, lines 245–293) requires
conveying Corresponding Source with object code via one of options (a)–(e).
For an online installer that fetches the binary from the publisher's server
at install time, option (d) — access from a designated place plus equivalent
source access through the same place at no further charge, with "clear
directions next to the object code" and an obligation that source "is
available for as long as needed" — is the candidate mechanism the current
offer implements. Option (b) (written offer ≥3 years) and bundling source
are the alternatives. Which characterization fits "BMD conveys / does not
convey" when its installer merely downloads the publisher's verbatim,
hash-pinned archive is a legal determination, not an engineering one.

## Phase 5.2A status (2026-12-13)

The owner indicated via the Phase 5.2 questionnaire that confirmation exists
("details via Other"), but no reviewer identity, date, scope, or conclusion
text reached the project record. **No confirmation is present in any project
document as of this writing**, so RC-05 remains **LEGAL REVIEW REQUIRED**.
To close it, record here: reviewer identity/authority, review date, exact
distribution model + source-offer arrangement reviewed, conclusion, and any
conditions — verbatim or by reference to the confirmation document. Until
then this brief's §10 list stands unchanged, and no compliance is claimed.

## 10. What remains uncertain / what must be confirmed

1. Conveyance characterization of the download-at-install model, and the
   correct §6 subsection.
2. Whether pointing at the upstream commit + Gyan page satisfies
   "equivalent access … through the same place" and the availability
   duration obligation — and who guarantees availability if the third-party
   URLs move.
3. Completeness: bundled GPL libraries (libx264/libx265/etc.) sources, and
   any Gyan build-specific changes beyond the named commit/config.
4. Whether the offer wording needs strengthening (e.g. explicit no-charge
   access statement, offer validity/contact) under the chosen subsection.

**Confirmation required:** a recorded maintainer/legal decision naming the
mechanism (and any text/bundling changes it directs), attached to the
release record. Until then RC-05 stays LEGAL REVIEW REQUIRED and
publication-blocking. No binary, build, or offer wording was changed in
Phase 5.1 to manufacture resolution.

## Legal review checklist (Phase 6, for the confirming reviewer)

To close RC-05, record each item explicitly (reviewer name/authority, date):

- [ ] Distribution model confirmed against reality: online installer
      downloads the hash-pinned Gyan zip verbatim at install time; BMD
      links nothing and modifies nothing.
- [ ] Conveyance characterization decided (who conveys what, when) and the
      GPLv3 §6 subsection relied upon named (candidate: §6(d)).
- [ ] Corresponding Source completeness confirmed for this binary,
      including bundled GPL libraries (libx264/libx265/libvpx/libmp3lame/
      libopenjpeg per the builder README) and any Gyan-specific changes
      beyond upstream commit `74e4393595` — or the specific additional
      sources identified.
- [ ] Source-access mechanism confirmed: commit URL + ffmpeg.org + Gyan
      release page reachable at no charge; availability-duration obligation
      accepted by a named party.
- [ ] Offer wording approved as-is, or required edits listed (no-charge
      statement, validity/contact, subsection-specific language).
- [ ] Conclusion recorded verbatim: approved mechanism / changes required /
      not approved — with any conditions attached.

Until every box is evidenced, RC-05 remains **LEGAL REVIEW REQUIRED** and
publication-blocking. This checklist is an engineering evidence index, not
legal advice.
