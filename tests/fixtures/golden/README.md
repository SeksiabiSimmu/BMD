# Golden fixtures (Phase 14 WP1)

Deterministic synthetic signals shared by the Python detectors and the
portable JS prototype (`tests/js/audio_core_portable.js`).

- **Source of truth for signals:** the established generators in
  `tests/audit_bpm_key.py` (`bpm_signal`, `_prog`, fixed seeds).
- **Files:** 16-bit PCM mono WAV @ 8000 Hz + `golden.json`. Each record holds
  `generation_expected` (construction truth), SHA-256 of the WAV, and the
  established Python outputs on the exact decoded bytes (`python_got`,
  `python_fallback_key`, `python_production_key`).
- **These are behaviour snapshots, not accuracy claims** and not human labels.

## Regeneration (explicit, reviewable)

```
python scripts/make_phase14_golden.py
```

Review the diff like code. If `python_got` changes, detector behaviour
changed — explain it, don't just refresh. `tests/test_phase14.py` pins
regeneration == committed fixtures byte-for-byte, so drift fails loudly.

**Never hand-edit `golden.json` or WAVs.** To add a case, extend
`bpm_cases()`/`key_cases()` in the generator script.
