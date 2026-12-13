# Audio Intelligence Benchmark — synthetic v1

- Generated: 2026-12-13T02:24:05Z · dataset `bmd-synthetic-v1` (seed 20261007, CC0 synthetic — see script docstring)
- Environment: Python 3.12.16 · key path: Goertzel/KK fallback (numpy unavailable in this environment)
- Algorithms: bmd-audio-core-production (E1 tempo prior + HPCP/EDMA key, KK fallback) · intelligence bmd-intelligence-1

| Expected BPM | Detected | Class | Confidence | Ambiguity |
|---|---|---|---|---|
| 60 | 60 | exact | 0.795281714252461 | double-time |
| 85 | 85 | exact | 0.8232081794843809 | double-time |
| 90 | 90 | exact | 0.8271179488213227 | double-time |
| 120 | 120 | exact | 0.8756159426535592 | double-time |
| 128 | 128 | exact | 0.8876690318052917 | double-time |
| 174 | 174 | exact | 0.9683697768528343 | none |
| 200 | 100 | half | 0.3493417560882898 | double-time |

| Expected key | Detected | Camelot | Exact |
|---|---|---|---|
| C | C | 8B | True |
| G | C | 8B | False |
| F | C | 8B | False |
| Am | C | 8B | False |
| Dm | C | 8B | False |
| Em | C | 8B | False |

BPM exact 86% (classes {'exact': 6, 'half': 1, 'double': 0, 'other': 0, 'missed': 0}); key exact 17%.
Clipping: planted→present=True, clean→none=True.
Spectral centroid ordering correct: True (220.9 Hz vs 2129.6 Hz).
Fingerprint similarity: identical=1.0, transposed(+2 semitones)=0.0.
Median case 0.375 s, max 0.937 s, peak traced memory 7739216 bytes (one BPM case).

> Synthetic signals are a regression/characterisation corpus, not a substitute for human-labelled accuracy validation (0 labels to date — see evaluations/BPM_KEY_AUDIT.md).
> Key figures above are path-dependent: this run used the Goertzel/KK fallback (no NumPy). The production HPCP+EDMA path measured 43.0% exact / 57.6% precision on the GiantSteps holdout (evaluations/BPM_KEY_AUDIT.md) — pure-sine synthetic progressions are a known weak spot for the fallback and must not be read as production accuracy in either direction.
