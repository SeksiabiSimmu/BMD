# Browser Decode Parity — Chromium Web Audio vs ffmpeg (Phase 19 WP1)

*Machine-readable detail: `decode-parity.json`. Reference side:
`scripts/phase19_browser_decode.py`; harness: `decode-harness.html` (30 tracks,
first 30 sampling entries; corpus MP3s are 120 s previews — both decoders see
the same files; corpus `duration_s` metadata is full-track and not the file).*

## Headline findings

- **Decode succeeds everywhere:** 30/30 tracks decode in Chromium
  (48 kHz context, stereo sources) and render to mono 8000 Hz. Mean decode
  305 ms/track, render 10.6 ms/track (this machine, one cold run).
- **PCM is never identical.** Every track classifies as
  *Channel/downmix differences*: first-segment sample counts match exactly
  (400 000 = 50 s @8 kHz, 0 diff on all 30), but RMS differs by 8–79%
  relative — Chromium's OfflineAudioContext mono downmix gain/content
  differs from ffmpeg `-ac 1` (swresample) per track stereo balance.
  Resampler phase differences ride on top; bytes never match.
- **Downstream impact is material:** JS window BPM on browser-decoded audio
  agrees with Python on identical ffmpeg samples in **11/30** tracks
  (vs Python production full pipeline: 16/30). Flips concentrate in octave
  arbitration (e.g. 86↔172, 70↔140, 92↔184) and gated refuses
  (JS `None` where Python answers) — envelope shape changes from
  downmix+resampling move borderline arbitration, they do not merely scale.
- No codec failures, no duration/boundary diffs at segment level,
  no unsupported inputs in this subset. Malformed-input handling is pinned
  by unit tests (Phase 12/18 refusal suites), not by corpus files.

## Interpretation

Browser-native analysis on Web-Audio-decoded audio is **not** a drop-in
replacement for the ffmpeg production decode at decision level: roughly
half of tracks change a window-level BPM decision. The E2E prototype
(WP4) therefore stays preview-only behind the off-by-default flag, and any
future authority discussion must first solve downmix/resampler equivalence
(e.g. replicate ffmpeg's swresample behaviour in JS, or accept and bound
the divergence with human-labelled evaluation). Matching Python parity
(Phase 18) was measured on identical decoded PCM and does not transfer
through a different decoder — the two measurements are kept separate here.
