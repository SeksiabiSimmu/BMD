# History

A concise overview of how Brave Music Downloader evolved. This page is
orientation only — it is not current guidance, and it does not reproduce
the archived record. For shipped behaviour, use the live guides linked
from [`README.md`](README.md) in this folder.

## Evolution

BMD began as a YouTube audio downloader: a Brave/Chromium extension
queued tracks and a local Python helper downloaded and converted them
to WAV with embedded tags. The 2.x line added FLAC/MP3 output, embedded
metadata and artwork, BPM and then musical-key detection, an
installation manager (setup assesses the machine before offering
Install/Repair/Uninstall), SHA-256-pinned tool downloads verified at
install time, and a guarded release pipeline (version-consistency,
extension, payload and reproducible-build gates).

BMD 3.0 (2026-12-13) made the extension the whole application while
keeping the helper as an internal local engine: Native Messaging
protocol v2 (negotiated handshake, structured errors, idempotency,
threaded slow lane), schema v5, an indexed music library with search,
playlists and duplicate review, an integrated player over a
token-gated loopback media service, per-track audio intelligence
(loudness, clipping, silence, spectral features, fingerprint), Metadata
and Audio Studios with protected originals, an optional off-by-default
AI assistant, DJ recommendations and local analytics. Production
BPM/key detectors were carried over unchanged. BMD 3.0.1 (2026-12-13)
was a patch release: capability-based helper compatibility, library
paging, decode-timeout and malformed-input hardening, and documentation
consolidation.

After 3.0.1, the dashboard was redesigned (UI Phases 03–10, shipped in
3.1.0): a token-based design system and seven-destination
shell, health-strip Overview, tabbed Downloads with playlist import, a
Music Library detail drawer (intelligence/metadata/audio/DJ subviews),
grouped Metadata and Audio Studios, range-honest analytics, a hardened
optional AI assistant, grouped Settings, and a summary-first Diagnostics
page — verified by the redesigned JS/browser suites and research below.
No protocol, schema or installer changes accompanied it.

## Research milestones

BPM/key detection was developed through staged experiments on synthetic
corpora and real-world benchmarks (including a 600-track GiantSteps+
EDM benchmark), plus browser-decode parity work for the experimental
in-browser preview. Accuracy remains **not human-validated** (0 human
labels collected); the authoritative research record, its datasets and
its limits live under [`../evaluations/`](../evaluations/README.md),
chiefly [`../evaluations/BPM_KEY_AUDIT.md`](../evaluations/BPM_KEY_AUDIT.md).

## Where the complete record is preserved

The full pre-cleanup documentation tree — every phase/stage report, the
BMD 3.0 specification set, release-candidate and publication reports,
owner decisions and the former `docs/history/` archive — is preserved
unchanged in git history at the pre-cleanup commit
`4603dd6` (BMD 3.0.1 baseline), also kept locally on the archival
branch `archive/docs-before-consolidation-v3.0.1` pointing at that
commit. On GitHub, any removed file can be read at that commit, for
example
`docs/history/DEVELOPMENT-HISTORY.md` under commit `4603dd6`
(<https://github.com/SeksiabiSimmu/BMD/tree/4603dd67510777f8098877b9eefd294d75b11479/docs/history>).

Verification claims need care: automated CI suites, local development
runs, real-machine testing, clean virtual-machine testing and research
benchmarks are different evidence and are never interchangeable. Claims
such as a recorded clean-VM installation were not made for 3.0.0/3.0.1
and remain outstanding; the per-release record is in the archived
publication reports at the commit above.
