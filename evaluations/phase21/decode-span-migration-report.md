# Decode-Span Migration Report (Phase 21 WP2)

*Machine-readable: `decode-span-migration.json`
(`scripts/phase21_span_audit.py`). Old span simulated exactly: corrected
segment's last 400,000 samples (the 1,600,000-byte tail cap). Detector code
identical both sides — every difference is audio-span only.*

## What changed and why

`helper.command(binary=True)` truncated stdout to the last 1,600,000 bytes,
written for a presumed 50 s decode. `decode_mono` actually requests up to
`DECODE_SECONDS=120` s (3,840,000 bytes), so for any file longer than 50 s
the short-track path silently analysed the **last** 50 s instead of the
documented opening stretch. Phase 20 derived the cap from the decode
constants. All corpus files here are 120 s previews taking that path, so
**all 200 tracks were span-affected**.

## Quantified impact (200 tracks, old tail-span → corrected opening span)

| Output | Changed |
|---|---|
| BPM | **49/200** tracks |
| Key | **93/200** tracks |
| BPM refusal gained / lost | 4 gained / 0 lost |
| Key refusal gained / lost | 32 gained / 28 lost |
| E1 flips | 19 tracks |

Representative examples:

- `997069` (Breaks): BPM 130→130, key F→C (same tempo, different tonal centre heard)
- `6235742` (Breaks): BPM 280→140 (section disagreement both spans; aggregation over more windows)
- `5622199` (Drum & Bass): BPM 130→109 with E1 newly applying; key gained (Dm)
- `4510650` (Dubstep): BPM 146→146, key gained (D#m), confidence 0.46→0.63

## Interpretation

- More context ≠ proven accuracy: the corrected span is the *documented*
  design (opening decode + spread windows), but whether it improves
  perceived-tempo/key accuracy is exactly what the pending human dataset
  must answer. No accuracy claim is made from this audit.
- User-visible consequence: re-downloading or re-analysing the same track
  with a fixed build can legitimately produce different BPM/key tags
  (49/200 BPM, 93/200 key on this corpus). Historical tags in existing
  libraries are not rewritten by this fix.
- No unexpected regressions found: refusal losses are symmetric key churn
  (32 gained / 28 lost, net +4 answered), BPM refusals only decrease,
  and every change traces to span (detector code identical by construction).
- Memory/output bound verified: cap = `DECODE_SECONDS*DECODE_RATE*4`
  exactly covers the documented decode; regression tests pin
  full-stretch delivery and 4-byte alignment (`test_phase20.py`).
  Incomplete/malformed binary output still degrades to no-tag via the
  existing best-effort analysis path.
