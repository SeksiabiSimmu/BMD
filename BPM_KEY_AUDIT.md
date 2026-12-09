# BPM & musical key detection audit — 2026-12-09

Reproducible suite: `tests/audit_bpm_key.py` (stdlib only, seeded generators; expected values are the
generation parameters). Run: `python tests/audit_bpm_key.py`. All results below are **synthetic**
signals with known ground truth, plus end-to-end checks through the real FFmpeg decode path.
No real-world music was measured, and no live in-browser playback test was run (see Limitations).

## Architecture (as found)

The extension does no audio analysis. `content.js`/`background.js` queue a YouTube URL over native
messaging; the Python helper downloads the source, decodes the first 30 s to mono 8 kHz float PCM
(`decode_mono`), and runs `detect_bpm`/`detect_key` in `app/helper/audio_core.py`, writing `TBPM`/
`TKEY` tags. Browser audio restrictions therefore cannot interfere with analysis.

## Bugs found and fixed (`app/helper/audio_core.py`)

1. **Half-time BPM errors** (160→80, 174→87, rock 120→60). Root cause: raw autocorrelation of the
   onset envelope scores the two-beat lag above the one-beat lag whenever a clap/snare accents
   alternate beats (measured A(2L)=0.97 > A(L)=0.76). Fix: Fourier tempogram — each candidate tempo
   scored by DFT magnitudes at f, 2f, 3f (weights 1, ½, ⅓) via Goertzel recurrence, with a
   subharmonic preference (slower octave wins when it scores ≥ 0.8× the peak).
2. **White noise reported as 61 BPM.** Root cause: no strength gate — any positive autocorrelation
   peak passed. Fix: refuse when no candidate reaches 5× the mean candidate score (noise ≈2.6×,
   real pulse patterns >10×).
3. **C minor / C# minor refused; bass-heavy Am refused.** Root cause: minor tonic margins measured
   0.039–0.069 against the 0.05 gate (winner always correct), contradicting the documented design
   that opening/closing tonic emphasis separates relative keys. Fix: first/last chroma blocks weigh
   1.5×. Thresholds unchanged; a tonic-less loop and a C→G modulation are still refused.
4. **DC offset reported as "C".** Root cause: DC leaks through Hann sidelobes into the lowest
   Goertzel probes. Fix: subtract each block's mean before probing.

Regression tests added in `tests/test_app.py` (`test_bpm_octave_errors_and_noise`,
`test_low_minor_keys_bass_heavy_and_dc_offset`).

## Results (synthetic ground truth)

| | Before | After |
|---|---|---|
| BPM correct | 23/33 (70%) | **30/34 (88%)** |
| BPM half-time / double-time / wrong / missed | 5 / 2 / 2 / 1 (+ noise false positive) | 1 / 3 / 0 / 0 |
| BPM mean \|error\| (correct cases) | 0.09 BPM | 0.0 BPM |
| Key correct | 31/34 (91%) | **34/34 (100%)** |
| Key edges (silence/DC/noise/atonal/short) | DC false positive | all refused |

BPM covers 60–200 in 16 steps (four-on-the-floor exact at every tempo), EDM hats at 85/128, rock,
syncopated eighths, DnB at 174 (sparse and with 16th hats), durations 5/10/20/30 s, and three windows
of one 60 s track (identical results). Key covers all 24 major/minor keys, harmonic minor, bass-heavy,
percussion at 128 BPM, scale melody, and a single triad — root-note and major/minor accuracy 34/34.

End-to-end through real FFmpeg (`decode_mono` on generated WAVs at 8 kHz mono, 44.1 kHz stereo,
48 kHz mono): 128 BPM + A minor exact in all three; corrupt and missing files return `None`.
Performance per 30 s excerpt: BPM 0.05 s, key 0.27 s (pure stdlib Python, no new dependencies).

Existing suites: `test_app.py` 71/71 pass; `scripts/check_extension.py` clean. `test_release.py` has
one pre-existing failure (`README.md` CRLF gate) from uncommitted changes already in this checkout —
unrelated to audio code and left untouched.

## Remaining known issues (honest list)

- **Double-time on sparse slow patterns**: synthetic hip-hop at 72/90 BPM and rock at 95 BPM with
  eighth-note hats read at 144/180/190. The eighth-note rate genuinely dominates these patterns;
  correcting it offline broke true fast tempos, so it is documented, not papered over.
- **Sparse half-time pattern at 140** (kick on 1, snare on 3 of each bar only) reads 70 — the beat
  is not articulated in the signal, so this is arguably correct perception, kept as a scored miss.
- **First-30-seconds only**: intros/breakdowns dominate the estimate; rubato or gradual tempo drift
  is reported as one number. Sections of one synthetic track were consistent; real tracks will vary.
- **Synthetic ≠ real music**: generators use clean synthesized drums/chords. Real-world accuracy
  (timbre, mixing, vocals, compression) was not measured — no labeled real tracks were available
  in this environment, and none were fabricated.
- **No live-browser test**: no Chromium automation was available here. Integration was verified via
  the extension checker, the mocked pipeline tests, and the real decode path; the extension JS is
  unchanged and contains no audio code by design.

---

# Stage 2 addendum — double-time repair, multi-window analysis, real-world validation

## What changed (all in `app/helper/audio_core.py`, stdlib only, TBPM/TKEY format unchanged)

1. **Double-time arbitration.** When the tempogram peak may be doubled eighth-notes, the peak is
   halved only when three cues agree: the half-tempo candidate reaches ≥0.55× the peak harm score,
   the mean onset strength at the true beat's offbeats is ≤0.42× on-beat strength, and a mild
   tempo prior (~110 BPM centre) prefers the slower reading. Single-cue rules were measured and
   rejected: low-band tempograms and amplitude alternation alone also fire on genuine DnB/rock.
   Rock at 95 BPM and hip-hop at 90 BPM (with and without eighth hats) now read correctly;
   genuine 144–200 BPM four-floor, EDM-hats 170 and DnB 174 are unchanged. A 72 BPM hip-hop
   pattern remains doubled (offbeat ratio 0.45, prior against) — documented, not tuned around.
2. **`detect_bpm_detailed()`** returns `{bpm, confidence, alt_bpm, contested, sections}`.
   `detect_bpm()` keeps its int-or-None contract. A pattern articulating only every second beat
   (sparse 140) now reports `bpm=70, alt_bpm=140, contested=True` instead of a silent guess.
3. **Multi-window analysis.** Decoding now takes the first 120 s (was 30 s). Audio over 35 s is
   read in 30 s windows, clustered within 2.5% and weighted by reading strength; a drumless
   intro window simply abstains. A 120→140 BPM track reports both tempos as contested, and a
   118→122 drift tracks per section (118/119/120/121). The single `TBPM` tag still gets the
   dominant tempo; ambiguity is exposed via the API, not the tag.
4. **Key blocks** are spread through the decoded audio (up to 8 blocks) instead of only the
   opening, and silent blocks are skipped wherever they occur (previously a silent opening
   block made `detect_key` return `None` for the whole track). All gates unchanged.

## Results

| Suite | Stage 1 | Stage 2 |
|---|---|---|
| Synthetic BPM (scored) | 30/34 (88%) | **37/40 (92%)** — misses: hip-hop 72 ×2 (double), sparse-140 (ambiguous by construction, now flagged) |
| Synthetic key (scored) | 34/34 | **35/35** (incl. silent-intro case); edges all refused; modulation still refused |
| Real-world BPM (below) | not measured | **3/8 within 3%**, 2 refused, 1 doubled, 1 halved (rival reported), 1 at 107 for a published 214 (outside the 60–200 range by design) |

**Real-world validation (new).** Eight CC-BY tracks by Kevin MacLeod via incompetech
(`pieces.json` artist-published BPM as ground truth; files kept outside the repo, attribution
CC-BY 4.0): correct at 124, 128, 160; "Deep and Dirty" (140) read 70 with alt 140 contested —
its harm scores genuinely split 0.97:1; "Space Jazz" (89, swung) read 178; soft-attack
"Late Night Radio" (72) and "Paradise Found" (105) were **refused** by the strength gate
(harm ratios 4.7 and 2.6 vs the 5× gate — soft brushes/steel-drum onsets, correct peaks but
weak evidence; refusing rather than guessing is the documented trade-off, and retuning the
gate on one track would endanger the noise rejection). Key was not scored on real tracks:
the source publishes no key annotation, so none was fabricated. Real-world accuracy is
therefore **not** represented by the 92% synthetic figure.

**Performance (measured, 120 s real track):** FFmpeg decode 0.16 s; BPM detailed 0.23 s;
key 0.34 s; ~10 MB traced allocations beyond the decoded samples. Stage-1 timings preserved
for ≤30 s audio (single-window path).

**Browser test attempted, not achieved:** headless Brave (installed, Chromium-based) with
`--load-extension` crashed in the GPU process in this sandbox and produced no DOM, so no
live in-browser claim is made. Extension integrity rests on `check_extension.py` (clean),
the 72-test `test_app.py` suite (all pass, incl. mocked BPM/key tag-writing pipeline), and
the unchanged extension JS (it contains no audio code by design).

**`test_release.py` status:** still 1 pre-existing failure — the root README CRLF/version
gate tripping on uncommitted changes that predate this work in the checkout. Unrelated to
audio code; left exactly as found, per instructions.

## Remaining limitations

- 72 BPM hip-hop patterns still double; real swung/soft music (jazz, brushes) is refused or
  read at the swing subdivision — the tempogram has no swing model.
- Tempos above 200 BPM fold into range (214 → 107); by design of the 60–200 tag range.
- Multi-window aggregation uses the first 120 s only; a track whose main section starts
  later, or that genuinely changes tempo, yields a dominant tempo plus a contested flag,
  not a tempo map in the file tags.
- Real-world sample is small (8 tracks, one artist/library, electronic-leaning) and key
  ground truth is absent for it; treat real-world performance as indicative, not statistical.

---

# Stage 3 addendum — swing arbitration, 50–300 BPM range, full-track sampling, 32-track validation

## Changes (all in `app/helper/audio_core.py` + `app/helper/helper.py`; TBPM/TKEY unchanged)

1. **Range 50–300 BPM** (`BPM_RANGE`). 40 was measured and rejected: a sparse genuine 85 BPM
   pattern collapses to 42.5 under the subharmonic preference (envelope-identical to a genuine
   40). Sub-50 pulses fold to double tempo, documented. Genuine 205/214/220/240/260/280/300
   four-floor all read exact; a published 214 BPM track now reads 214 (was 107). The
   subharmonic preference gained a tempo-prior guard (blocks extreme collapses only).
2. **Swing arbitration.** Subdivisions are located by folding the onset envelope at a slower
   candidate period: straight subdivisions sit at phase 0.500 of the beat, swung ones measurably
   off it (synth 0.62-swing and a real jazz track both deviate ≥1 of 16 phase bins, the jazz
   track 3). When the slower candidate also scores ≥0.55× (half) or ≥0.8× (third) of the peak,
   the peak is reinterpreted at the slower tempo. Genuine fast straight tempos are protected by
   the harm gate (~0.29 measured). The published-89 BPM swung jazz track now reads 89 (was 178);
   synthetic swung patterns at 89/120 read exact. Cluster weighting now uses raw-peak evidence
   so arbitrated windows are not outvoted by unarbitrated ones.
3. **Subdivision-pulse guard.** A steady eighth-note pulse whose accents fall every fourth
   cycle (cycle-amplitude modulation / accent ratios, both measured against genuine fast
   patterns) is read at the slower beat. Both accent metrics are generator-sensitive at the
   margins (documented in code); genuine 200–300 BPM patterns measured safe.
4. **Soft-music rescue (detailed API only).** Sub-gate windows are retained with their evidence
   strength; if no window passes the gate but ≥3 gated windows independently agree within
   2.5% with evidence ≥2.5, the detailed result reports that tempo at capped low confidence,
   flagged `rescued`. `detect_bpm()` withholds rescued readings, so no guessed tempo reaches
   a file tag. Unit-tested directly; on the final real-world run no track needed it (the wider
   grid lowered candidate means enough for soft tracks to pass the ordinary gate).
5. **Full-track sampling.** `probe_duration()` (ffprobe) + `decode_segments()`: tracks over
   150 s are sampled as 3–4 seek-decoded 30 s windows spread to the end of the track instead
   of only the first 120 s. The helper now analyzes segments (`bpm_from_segments`,
   `detect_key_segments`); detailed results gained `section_times`. Short tracks keep the
   previous single-decode path byte-for-byte in behaviour.

## Results

| Suite | Stage 2 | Stage 3 |
|---|---|---|
| Synthetic BPM (scored) | 37/40 (92%) | **48/52 (92%)** on an expanded set (range extremes, swing, segments) |
| Synthetic key (scored) | 35/35 | **36/36** (incl. segment case) |
| Range | 60–200 | **50–300** (40 folds to 80 by design) |

Synthetic misses: four-floor 40 (below floor, by design), hip-hop 72 ×2 (still doubled —
offbeat ratio 0.45 sits above every cue threshold that keeps genuine DnB safe), sparse-140
(ambiguous by construction, reported contested with alt 140).

**Real-world (32 tracks: the stage-2 eight plus 24 more, all Kevin MacLeod CC-BY via
incompetech, artist-published BPM as ground truth, run through the actual helper path
`decode_segments → bpm_from_segments → detect_key_segments`):**

- Within 1% (≡ within 3% ≡ within 5% — correct readings are exact): **14/32 (44%)**
- Answered 29/32, refused 3; half-time 5, double-time 9, wrong 1; MAE 42 BPM and median
  absolute error 14 BPM over answered tracks (octave errors dominate both)
- Ambiguity-aware: the published tempo is the dominant reading **or** the reported rival in
  **25/32 (78%)**; 21/32 results are flagged contested
- Note: this library catalogue is cinematic music with strong eighth-note ostinatos whose
  published BPM follows score convention — a harder and different distribution from
  commercial EDM/pop. Treat as a stress test, not a population estimate.
- Stage-2 subset under stage 3: Cloud Dancer 214 ✓ (was folded 107), Space Jazz 89 ✓ (was
  178), Mesmerizing Galaxy regressed 124→248 (range extension admitted the subdivision
  candidate; its rival 124 is reported), Paradise Found None→210 and Late Night Radio
  None→144 (answered rather than refused under the wider grid; both wrong vs published).
- Key: still no published ground truth in this source — real-world key accuracy remains
  unverified (outputs recorded in the run JSON, unscored).

**Performance (measured):** 370 s track — segmented decode (4×30 s seeks) 0.21 s, BPM+key
analysis 0.68 s. Short-track path unchanged.

**Browser:** Brave 158.1.100.62 headless (`--headless=new`, several GPU/software-rendering
flag combinations) crashes its GPU process and emits no DOM even for `about:blank` in this
sandbox. Not verified in a live browser; extension integrity rests on `check_extension.py`
(clean), 73 passing `test_app.py` tests (incl. the mocked tag-writing pipeline, updated to
the segment API), and the real helper-path runs above. Extension JS unchanged.

**`test_release.py`:** back to the single pre-existing failure (root README version/CRLF
gate, predating this work; untouched). One self-inflicted regression during stage 3 — a
Windows `write_text` converted `audio_core.py` to CRLF, tripping four more gate tests —
was caught by those tests, converted back to LF, and re-verified (73/73 app tests, audit
unchanged). Recorded here because the gate working as intended is what caught it.

## Remaining limitations

- Real-world octave selection on ostinato-driven library music is at the information limit
  of envelope features tried (harm ratios, offbeat ratios, low-band magnitudes, priors and
  accent modulation all overlap between classes on n=32). The rival tempo is usually
  reported; the dominant pick is wrong in ~28% of tracks.
- 72 BPM hip-hop (synthetic) still doubles; swung *genuine* fast tempos would be read slow
  by the swing cue — accepted ambiguity, documented in code.
- Tempos below 50 BPM fold upward; above 300 is out of range.
- Full-track sampling takes 3–4 windows; a main section between windows can still be missed,
  and tempo changes are summarized as dominant + contested, not a tempo map.
- Real-world key accuracy remains unverified (no key ground truth in the source).

---

# Stage 4 addendum — spectral-flux experiment, 100-track validation

## Baseline re-established

Audit 48/52 BPM (92%), 36/36 key; `test_app.py` 73/73 (with pinned tools restored from
`.release-cache` into a scratch dir — the installed copy was deleted at the user's request
in stage 3's aftermath; without tools the suite shows 5 failures/18 skips, all
missing-tool artifacts, no code failures); `check_extension.py` clean; `test_release.py`
one pre-existing failure (root README gate). Serena MCP was used for symbol overview and
caller tracing (`helper.py` is the sole production caller of the segment APIs).

## Spectral flux: measured, not integrated

Prototypes: (a) numpy STFT spectral flux, full/low/mid/high bands; (b) a product-feasible
stdlib filter-bank flux (one-pole bands at 250/2000 Hz, RMS-envelope positive differences).
Raw tempogram peaks were compared per method on 8 synthetic patterns and 10 real tracks,
including every stage-3 octave-error case available.

Finding: **no independent octave evidence.** Full, low (kick-band), mid and high flux all
reproduce the envelope detector's raw peak on the failing cases (hip-hop 72, rock 95,
Whip 126→248, Zanzibar 105→210, Paradise 105→210, Mesmerizing 124→248 class) — the
ostinato energy genuinely lives at the subdivision rate in every band. Flux ratios are
sometimes stronger (12–14× vs 9×) but point at the same tempo. Two marginal observations,
neither integrated: low-band flux independently lands on the shedded-down reading for the
swung synth case that the swing arbitration already handles, and full-band flux was the
only raw method correct on one window of George Street Shuffle (already correct via
multi-window aggregation). Per the stage brief ("if it cannot demonstrate measurable
benefit, do not integrate"), production code is unchanged. The reproducible experiment
lives at `tests/flux_experiment.py` (stdlib, synth-only; filter-bank env cost 0.03 s/30 s).

## Real-world validation expanded: 32 → 100 tracks

Same source (Kevin MacLeod CC-BY via incompetech, artist-published BPM), stratified by BPM
across the catalogue, decoded/analyzed through the actual helper path
(`decode_segments → bpm_from_segments → detect_key_segments`). Genre groups are keyword
heuristic over the catalogue's own `feel`/`instruments` metadata (documented, approximate;
no jazz group emerged from the metadata keywords).

| Metric (n=100) | Result |
|---|---|
| Exact (≤1%) | **34%** (within 3% 35%, within 5% 36% — correct readings are exact) |
| Half-time / double-time / wrong | 8 / 30 / 8 |
| Refused | 18 |
| Primary-or-alternative exact | 57% |
| Contested | 64% |
| MAE / median abs. error (answered) | 48.3 / 33.5 BPM (octave-dominated) |

| Group | n | Exact | Half | Double | Refused |
|---|---|---|---|---|---|
| electronic | 23 | 17% | 3 | 8 | 3 |
| acoustic | 32 | 41% | 2 | 8 | 6 |
| cinematic/orchestral | 15 | 40% | 1 | 3 | 4 |
| other | 30 | 37% | 2 | 11 | 5 |

Interpretation challenges, stated plainly: this catalogue's published BPM follows score
convention (quarter-note pulse of the written tempo) while the audio energy sits in
eighth-note ostinatos; the resulting "errors" are partly convention mismatches, which no
envelope/flux feature measured can resolve (all candidate features overlap between
classes at n=100, same as n=32). Octave ambiguity is reported (alt/contested) in 57% of
tracks where the published tempo is the rival. Do not quote 34% as expected accuracy on
commercial EDM/pop — different distribution, unmeasured here.

Key ground truth: probed MTG-Jamendo (annotations are genre/mood/instrument/tonal
taxonomies; no pitch-class key or BPM ground truth found). No suitable legally-accessible
key-annotated audio dataset was located in the timebox; real-world key accuracy remains
unverified. No annotations were fabricated.

## Performance

100-track evaluation wall time 59 s total (~0.6 s/track including segmented decode).
370 s track reference from stage 3 stands (decode 0.21 s + analysis 0.68 s). Filter-bank
flux measured at 0.03 s per 30 s band envelope but is not in the production path.

## Browser

Brave 158.1.100.62 headless retried with `--single-process --no-zygote` in addition to the
stage-3 flag sets: GPU command-buffer creation still fails, no DOM emitted even for
`about:blank`. Live-browser verification remains blocked by this environment; mocked
pipeline tests (73 passing) + real helper-path runs are the available evidence. The
installed native host was removed in stage 3 per user instruction, so a browser test
would additionally need a reinstall from the dev tree first.

## Regression status

Synthetic audit unchanged (48/52, 36/36 — no production code changed in stage 4);
`test_app.py` 73/73 with tools present; `check_extension.py` clean; `test_release.py`
1 pre-existing failure (root README gate, untouched). Git diff reviewed: stage-4 changes
are `tests/flux_experiment.py` (new) and this addendum; all other diffs are stage 1–3
work plus pre-existing user modifications preserved as found.

## Stage 5 recommendations (only what stage 4 evidence justifies)

1. A key-annotated, legally-usable benchmark remains the top gap for key validation.
2. Octave arbitration needs a genuinely new evidence type (e.g. timbre-aware kick/snare
   separation or beat-tracking with metrical priors) evaluated on a larger, genre-labelled
   set — incremental envelope/flux features are exhausted at current precision.
3. Reinstall-from-dev-tree + live browser verification once a working headless Chromium
   is available.

---

# Stage 5 addendum — independent beat tracker: metrical evidence works on synthetic, fails to generalize

## Research question

Can metrical structure (beat position, kick/backbeat placement, bar accents) identify the
actual beat when envelope periodicity and spectral flux cannot (both measured in stage 4
to reproduce the same octave peaks)?

## What was built (experimental, not integrated)

`app/helper/beat_tracker.py` (stdlib only, zero production references - verified by Serena
search): one-pole band onsets (kick <250 Hz, snare 250-2000 Hz, hats >2000 Hz - frequency
evidence, not source separation); candidate hypotheses from the tempogram (peak + octave/
third relatives + spaced local peaks); per-candidate Ellis-style DP beat tracking constrained
to the candidate period; evidences sampled at the tracked beats - kick-at-beat magnitude
(dilutes on nested finer grids whose extra beats land on empty offbeats), backbeat alternation
of the snare band at the accent-chosen bar offset, bar-accent modulation (kept at weight 0:
it flipped swung cases). Score = harm x (kick_at/max)^1.5 x (1 + 3*snare_term). Weights tuned
on the synthetic metrical suite only; execution via `tests/beat_experiment.py` (synth) and
`--real` (held-out 100-track set). Beat metrics: F1 at +/-70 ms, alignment MAE, and a
Cemgil-style interval-continuity fraction (simplified; not the full CMLS score).

## Results

Synthetic metrical suite (10 patterns with known beat times): harm-only 5/10 tempo, F1 0.80;
kick-only 6/10, F1 0.85; combined default **8/10, F1 0.92** (fixes hip-hop 72, subdiv-60,
triplet-90, rock-95; production detector scores 7/10 on the same suite). Correct-tempo cases
track beats at F1 0.97-1.00, alignment MAE ~35 ms, continuity 1.00. Known failures:
syncopated-140 (280; production's stage-3 accent guard handles it, tracker has no equivalent),
half-time-100 (50 with alt 100 - ambiguous by construction).

Held-out real 100 tracks (same recordings/annotations as stage 4): production 34 exact,
tracker alone **26**, combined (tracker when its confidence >= 0.6, else production) 34.
The synthetic gains do not generalize: real basslines fill the kick band, so kick-at-beat
dilution - clean on synthesized drums - does not separate octaves on real mixes, and the
tracker flips several correct production readings. Ablating the snare term alone flips
nothing on real data either (its synthetic contribution was the hip-hop-72/DnB separation,
which real backbeats do not reproduce at these feature definitions).

## Integration decision

Gate criteria (real improvement + no synthetic regression + overhead): overhead is fine
(0.19 s per 30 s window, ~2x production; 0.86 s over a 370 s track's segments), synthetic
regression is absent on its own terms, but real-world exact accuracy is worse (26 vs 34).
**Integration rejected.** The tracker remains a research component with its own tests
(`tests/test_beat_tracker.py`, 7 passing) and reproducible experiment (`tests/beat_experiment.py`);
production `detect_bpm`/`detect_bpm_detailed`, TBPM behaviour and rescued-reading safeguards
are untouched (stage-5 production diff is empty).

## Datasets and key validation

Beat-annotated licensed sets were probed: Ballroom (Surrey page unreachable in this
environment; distribution is agreement-gated), GiantSteps (request-gated), GTZAN
(Kaggle-gated audio; standard annotations are genre-only). No legally downloadable
beat-annotated set was obtainable in-session; beat ground truth therefore comes from
synthetic construction (exact) and tempo ground truth from the stage-4 incompetech set.
Key: MTG-Jamendo probed again - taxonomies are genre/mood/instrument/tonal, no pitch-class
key ground truth. Real-world key accuracy remains unverified; detector unchanged.

## Browser

Only Brave is installed (no Chrome/Chromium/Edge at standard paths); its headless mode
still crashes the GPU process with no DOM (stage 3/4 attempts, alternate flags including
--single-process). The installed native host was removed in stage 3 per user instruction,
so a live test would first need a reinstall from the dev tree - not done without instruction.
Status: not verified live; mocked suites + real helper-path runs remain the evidence.

## Regression status

Synthetic audit unchanged 48/52 BPM, 36/36 key; test_app 73/73 (with pinned tools restored
from .release-cache; without tools, failures/skips are missing-tool artifacts only);
test_beat_tracker 7/7; flux_experiment still reproduces stage-4 findings;
check_extension clean; test_release 1 pre-existing failure (root README gate).

## Modified files (stage 5)

- `app/helper/beat_tracker.py` (new, experimental)
- `tests/beat_experiment.py` (new, experiment harness)
- `tests/test_beat_tracker.py` (new, 7 tests)
- `BPM_KEY_AUDIT.md` (this addendum)

## Remaining limitations / Stage 6 recommendations

- Octave convention on real music remains unresolved by every feature family tried across
  stages 2-5 (envelope, flux, bands, metrical DP). New evidence types to try next would
  need timbre-level kick/snare classification (learned or spectral-template based) validated
  on a larger labelled set - and a beat-annotated licensed dataset (Ballroom/GiantSteps
  agreement flows) for proper beat metrics on real audio.
- Production detector remains the stage-3 system; its synthetic scores and safeguards are
  intact. Reinstall + live-browser verification still outstanding.

---

# Stage 6 addendum — timbre-aware recognition: two routes measured, neither beats production

## Pretrained route (investigated, rejected on evidence + licensing)

- YAMNet via community ONNX conversion (16 MB, scratch ONNX Runtime 1.32 - installed to a
  temp dir; `tflite-runtime` has no wheel for this platform/Python, TensorFlow/PANNs
  runtimes absent). The conversion itself is verified working (repo demo files classify
  correctly: cat 0.95, vacuum 0.93). Drum-class recall is nevertheless near-floor:
  synthetic kick/snare/hat patterns score Bass drum = 0.00-0.03; on real EDM tracks the
  maximum Bass drum probability over 20 s windows is 0.15 (Laserpack), 0.02 (Cloud Dancer),
  0.00 (Mesmerizing Galaxy ostinato). AudioSet drum labels are too weak/rare for event
  evidence at these thresholds.
- Licensing: YAMNet code is Apache-2.0; the TFHub/Kaggle model page was inaccessible in
  this environment (auth redirect), so weight terms could not be verified; the ONNX
  conversion's provenance/redistribution rights are unverified. Even with perfect recall
  it would not be shippable without a license-clean source. PANNs (CNN14, PyTorch) and
  VGGish (TensorFlow) need runtimes absent here and not present in the product's embedded
  Python; not pursued beyond documentation.

## DSP timbre classifier (built, measured, not integrated)

`app/helper/timbre.py` (experimental): onset events from the full-band envelope, features
per event = band energy shares (one-pole 250/2000 Hz bands), low-band decay, post-onset
pitchiness (autocorrelation), and low-band pitch drop (kick 1.39-1.55x vs bass 1.00 on
synthetic events - the one cleanly separating physical cue). Transparent scored rules with
an 'unknown' abstention below 0.35.

Measured behaviour:
- Isolated synth events: electronic kick, synth bass, snare classify correctly; acoustic
  kick abstains (score 0.31 < 0.35), hat reads as snare, bass pluck reads as kick,
  piano correctly non-kick.
- Mixed synth pattern (kick beats + bass eighths + snare backbeat + hats, all concurrent):
  kick precision is perfect (31/31 hits, 0 false positives) but snare/bass/hat events that
  coincide with other onsets merge into single labelled events - recall for those classes
  is 0. Single-label onset classification cannot separate concurrent sources sharing an
  onset, which is the normal case in real mixes.
- Tracker integration (timbre score envelopes replacing band envelopes in the stage-5
  tracker, weights frozen from stage 5): synthetic metrical suite drops to 7/10 (loses
  hip-hop-72 back to 144 and DnB-174 to 87 vs the band tracker's 8/10); held-out real-100
  exact: production 34, band tracker 26, **timbre tracker 33** - near production but not
  above it, with opposite-signed synthetic failures. Cost would have been ~0.82 s per 30 s
  for classification alone (autocorrelation pitchiness dominates) on top of tracking.

## Integration decision

Gate requires >34/100 real exact with no synthetic regression: **not met** (33/100, synth
regressions). Production unchanged (stage-6 production diff is empty); timbre.py and
timbre_experiment.py remain research components with their own tests (5 passing).

## Datasets (stage 6 research)

ENST Drums and IDMT-SMT-Drums public URLs unreachable at guessed paths; Slakh2100 located
via utilities repos (dataset terms not verified in-session, not downloaded); MedleyDB is
agreement-gated. No licensed drum-event dataset was obtained; all classification training/
tuning evidence is synthetic (reported separately), and the 100-track set remained untouched
by tuning (held-out, as in stages 4-5). Key ground truth: MTG-Jamendo re-probed - no
pitch-class key annotations; real-world key accuracy remains unverified.

## Browser / native host

Unchanged from stages 3-5 report: only Brave installed, headless GPU crash persists
(single-process attempt also fails), installed native host was removed in stage 3 per user
instruction and not reinstalled. Manual procedure, should a working headless Chromium
appear: rebuild via `scripts/build_release.py --out dist --require-pinned`, run the
generated setup, load `app/extension` unpacked, queue a track, and confirm TBPM/TKEY tags
plus rescued-reading withholding (helper logic: `bpm_from_segments` detail with
`rescued=True` writes no tempo tag; covered by unit tests in test_app.py).

## Regression status

Audit unchanged 48/52 BPM, 36/36 key; test_app 73/73 (pinned tools from .release-cache via
BMD_TEST_TOOLS); test_beat_tracker 7/7; test_timbre 5/5; check_extension clean;
test_release 1 pre-existing failure (root README gate).

## Modified files (stage 6)

- `app/helper/timbre.py` (new, experimental)
- `tests/timbre_experiment.py` (new, experiment harness)
- `tests/test_timbre.py` (new, 5 tests)
- `BPM_KEY_AUDIT.md` (this addendum)

## Stage 7 recommendations (evidence-supported only)

1. If timbre work continues, it needs either a license-clean pretrained drum-event model
   with demonstrated recall on real mixes, or trained-on-real-data features - hand rules
   and YAMNet both measured insufficient. Do not re-run these two routes.
2. The remaining real-world lever is annotation convention (published BPM vs subdivision
   energy), which is information the audio may not contain; the contested/alt reporting
   is the honest product surface for it.
3. Key validation still blocked on a licensed key-annotated benchmark; browser verification
   still blocked on a working headless Chromium + reinstall decision.

---

# Stage 7 addendum — structured tempo results, decomposed confidence, pipeline reliability

## Baseline

Audit 48/52 BPM, 36/36 key; test_app 73/73 (pinned tools restored from .release-cache;
without them the delta is missing-tool skips/failures only). Serena used for caller tracing
(`detect_bpm_detailed` sole internal caller is `detect_bpm`; production callers are
`helper.py` segment APIs).

## Structured result (additive; existing keys and semantics preserved)

`detect_bpm_detailed()` / `bpm_from_segments()` now also return:

- `candidates`: [{bpm, relationship, score}] - primary always present when bpm is not None;
  the alternative only when detector evidence supports it (octave rival ratio >= 0.55 or a
  rival section cluster), never merely because a subdivision ratio is mathematically possible.
- Relationships via `_relationship(primary, alt)`: 'double-time' (alt = 2x primary +/-2%),
  'half-time' (alt = primary/2), 'triplet-related' (alt = 1.5x or 2/3x), else 'subdivision'.
- `ambiguity`: one of 'none', 'double-time', 'half-time', 'triplet-related', 'subdivision',
  'swing-related' (a doubled rival where the primary came from swing arbitration),
  'section-disagreement' (rival tempo cluster from other windows), 'insufficient-evidence'
  (no reading). Priority: insufficient > section-disagreement > swing-related >
  relationship label > none.
- `confidence_detail`: decomposed components in [0,1] - signal_quality (window coverage,
  gated windows counting half), evidence_strength (dominant members' mean tempogram
  evidence / 20, capped), candidate_separation (1 - rival score), section_agreement
  (dominant cluster weight share).
- `confidence_label`: qualitative ('high'/'moderate'/'low'/'insufficient') derived from the
  existing confidence value but capped when contested (rival >= 0.85 of primary score caps
  at 'low', any contested caps 'high' at 'moderate'). The numeric `confidence` is explicitly
  a score, not a calibrated probability: a strong periodicity with a near-tied rival (sparse
  70/140 measures 0.91) is labelled 'low', as intended.
- `coverage`: (valid + 0.5*gated) / total analysis windows.
- Per-window readings gained a `swung` flag (swing arbitration fired) used by the taxonomy.

The existing `confidence` formula and `detect_bpm()` contract (including rescued readings
returning None) are byte-for-byte preserved; all new fields are additive keys.

## Section-level consistency

Sections already carried per-window tempos; stage 7 makes disagreement structural:
a rival cluster at >=40% of dominant weight surfaces as alt_bpm with ambiguity
'section-disagreement' (verified on a synthetic 120->140 BPM track). Coverage reports how
much of the analyzed span actually yielded readings. Single-window dominance behaviour is
unchanged (documented): one valid window among gated ones still decides, because gated
windows only vote via the rescue path when no valid window exists.

## Reliability hardening (production path audit)

Traced Download -> decode_segments -> bpm_from_segments/detect_key_segments -> tags.
Findings and fixes:
- `probe_duration`/`decode_window` now catch OSError from the command runner, so a missing
  ffprobe/ffmpeg executable degrades to None/[] instead of propagating (previously only the
  helper's broad except stood between a missing tool and a failed analysis; downloads were
  already protected there and remain so).
- Analysis exceptions still cannot fail a download (helper broad-except, verified by new
  test with a raising analysis mock: job completes, audio preserved, no TBPM written).
- Rescued readings still never reach TBPM (verified by new pipeline test); contested
  primaries still write their dominant tempo, and the completion message now names the
  rival: `BPM: 87 (alternative 174, contested)` (TBPM content unchanged).
- Invalid inputs: empty/corrupt/missing files decode to None segments; silence/DC/noise
  readings refuse as in stages 1-6; BPM outputs are grid-clamped to 50-300 by construction.

## Key validation on real data (GiantSteps+ EDM Key Dataset, Zenodo 10.5281/zenodo.4153506)

Licensed CC-BY-SA-4.0; 600 two-minute EDM excerpts with single-key annotations (some
multi-candidate/modal labels). Sampled 60 evenly spaced tracks, run through the production
path (`decode_segments` + `detect_key_segments`, production gates unchanged):

- Exact (pitch-class + mode, any listed candidate): **14/60 (23%)**; first-candidate exact 13/60.
- Refused (no key written): **37/60 (62%)** - the gates abstain heavily on real EDM/modal material.
- Among answered (23): exact 61%; errors: parallel-mode 2, relative 1, other 5, modal-GT 1.
- Synthetic 36/36 therefore does not transfer; the detector is conservative on real data -
  high abstention rather than confident error - and gates were not weakened on this evidence.

## Performance (measured)

2-minute excerpt: decode 0.13 s, BPM+key analysis 0.68 s. 370-second track: segmented
decode 0.23 s, analysis 0.73 s (stage-3 reference 0.21 s / 0.68 s - unchanged; the stage-7
fields are computed from values already gathered during aggregation).

## Browser / native host

Unchanged from stages 3-6: Brave 158 headless crashes its GPU process (no DOM even for
about:blank, multiple flag sets); only Brave is installed. The installed native host was
removed in stage 3 at user instruction and not reinstalled. Manual procedure is preserved
in the stage-6 addendum. Mocked tests + real helper-path runs remain the evidence; no
live-browser claim is made.

## Regression status

Audit 48/52 BPM, 36/36 key (unchanged); test_app 82/82 (9 new stage-7 tests: relationships,
structured fields, ambiguity taxonomy, contested/rescued/exception metadata behaviour,
missing-tool degradation); test_beat_tracker 7/7; test_timbre 5/5; check_extension clean;
test_release 1 pre-existing failure (root README gate). Experimental modules remain
unreferenced by production (Serena search: zero hits in app/).

## Modified files (stage 7)

- `app/helper/audio_core.py` - structured fields, relationship/ambiguity taxonomy,
  confidence decomposition + label caps, swung window flag, decode OSError guards.
- `app/helper/helper.py` - contested alternative named in completion message (TBPM unchanged).
- `tests/test_app.py` - TempoResultTests + 3 pipeline safeguard tests.
- `BPM_KEY_AUDIT.md` - this addendum.

## Stage 8 recommendations (evidence-supported only)

1. Key validation now has a licensed benchmark path (GiantSteps+): a full-600 run and
   per-genre breakdown would firm up the 23%/62%-refused picture; gate changes remain
   unjustified until that exists.
2. Octave convention on real music remains unresolved by every feature family tried in
   stages 2-6; the structured contested/alt reporting is the correct product surface.
   Any future arbitration change needs a larger labelled set than the 100-track benchmark.
3. Reinstall + live-browser verification once a working headless Chromium is available.

---

# Stage 8 addendum — full GiantSteps+ validation, threshold simulation, BPM reporting audit

## Baseline (frozen detector)

Git working tree captured before evaluation (stage 1-7 diffs + pre-existing user changes
preserved). Synthetic audit re-run: 48/52 BPM, 36/36 key. Production thresholds at
evaluation time: KEY_TONIC_MARGIN=0.05, KEY_MODE_MARGIN=0.015, KEY_MIN_FIT=0.45;
BPM_RANGE=(50,300). No production code changed during the baseline run; the only
production edit this stage is the decode_segments OSError hardening below, applied
afterwards and covered by tests (behaviour at the helper level is unchanged - it already
caught these exceptions).

## Workstream A: full GiantSteps+ key evaluation (600 excerpts)

Dataset: GiantSteps+ EDM Key Dataset, Zenodo 10.5281/zenodo.4153506, CC-BY-SA-4.0.
600 two-minute Beatport EDM excerpts; curated pitch annotations by Camhi & Faraldo
(`new_annotations`, 600 JSON files - some tracks list two candidates or modal labels;
Beatport's own key/bpm fields in original metadata disagree on some tracks and were
recorded as a secondary reference only). Evaluation sampled all 600 through the actual
production path (`decode_segments -> detect_key_segments`). An internal replica of the
scoring reproduced the production decision on 600/600 tracks (0 mismatches), certifying
the recorded margins/gaps/fits used for the threshold simulation.

| Metric | Result |
|---|---|
| Exact (any listed candidate) | **148/600 (24.7%)** |
| Exact (first candidate) | 133/600 (22.2%) |
| Answered (coverage) | 277/600 (46.2%) |
| Refused | 323/600 (53.8%) |
| Precision among answered | 148/277 = **53.4%** |
| Errors: relative 11, parallel 20, fifth 28, semitone 7, other 49, modal-GT 14 | |

By reference mode: major n=63 exact 32% / precision 62%; minor n=509 exact 25% / precision
55%; modal/other n=28 exact 0% (detector outputs only major/minor). By Beatport genre
(largest groups): Progressive House precision 78% (36 answered), Electronica/Downtempo 73%
(15), Trance 62% (21), Electro House 60% (20); worst: Drum & Bass 22% (9 answered),
Dubstep 22% (9), Techno 43% (14). 64 excerpts carry no genre metadata.

Confidence analysis: accuracy rises monotonically with both winner fit (48% -> 49% -> 70%
-> 80% across fit bins) and tonic margin (36% -> 51% -> 68% -> 75%), so the scores do
separate correct from incorrect - but even the top bins are 20-25% wrong, so neither is a
calibrated probability and neither justifies presenting answers as certain. Refusals are
concentrated where margins/fits are weakest by construction.

Reproducibility note: the stage-7 60-track sample re-evaluated inside this run gives
20 exact / 29 refused (vs 14/37 recorded in stage 7), with 8 tracks flipping
refused -> answered at strong margins. The extracted audio files are byte-identical
between runs and a rerun of a flipped track reproduces the stage-8 answer from both
extractions; the stage-7 cause (transient decode failures during that run, possibly from
reused first-pass extractions) was not isolated. The 600-track numbers above supersede
the stage-7 sample.

## Workstream B: threshold simulation (offline only, production unchanged)

Replaying saved per-track scores at alternative thresholds (proof of effect, not tuning -
the 600 are the evaluation set; any change would need an independent holdout):

| Change | Answered | Correct | Precision | Coverage |
|---|---|---|---|---|
| Production (0.05 / 0.45 / 0.015) | 277 | 148 | 53.4% | 46.2% |
| Tonic margin 0.02 | 307 | 161 | 52.4% | 51.2% |
| Tonic margin 0.12 | 190 | 116 | 61.1% | 31.7% |
| Fit >= 0.35 | 358 | 170 | 47.5% | 59.7% |
| Fit >= 0.65 | 65 | 46 | 70.8% | 10.8% |
| Mode gap 0.06 | 240 | 129 | 53.8% | 40.0% |

Every loosening trades precision for coverage roughly one-for-one in correct-per-added-answer
terms (fit 0.35: +22 correct for +59 incorrect); every tightening buys precision with coverage.
No threshold is adopted in stage 8, per the brief.

## Workstream C: BPM structured-reporting validation (real 100)

Re-running the stage-4 100-track set through the stage-7 structured result reproduces the
stage-4 headline exactly (primary exact 34/100, primary-or-alternative 57/100 - detector
behaviour unchanged). Ambiguity distribution: section-disagreement 24, double-time 23,
half-time 16, swing-related 12, insufficient-evidence 17, none 7, subdivision 1. Label
distribution: high 14, moderate 22, low 36, insufficient 28. Calibration warning, measured:
the 'high' label bucket is only 1/14 exact on real music (vs moderate 12/22, low 17/36) -
periodicity strength does not track octave correctness on real data, reinforcing that the
confidence score must never be presented as a probability on real tracks. Contested-correct
examples (Space Jazz, Laserpack, Cloud Dancer) and contested-wrong-but-alt-correct examples
(Paradise Found, Mesmerizing Galaxy, Deep and Dirty) verified by hand from the CSV.

## Workstream D: pipeline reliability scenarios

| Scenario | Result |
|---|---|
| Missing FFmpeg (runner raises OSError) | probe/decode degrade to None/[]; helper job completes, no tags |
| Missing FFprobe | falls back to single opening decode (tested) |
| One segmented window fails | surviving windows kept (tested) |
| Corrupt/empty audio | decode None -> no segments -> no tags, download intact |
| Analysis exception | caught in helper: download completes; no TBPM (tested) |
| Rescued BPM | never written to TBPM, no BPM claim in message (tested) |
| Contested BPM | dominant written; message names alternative (tested) |
| Key refusal | no key tag fabricated; download unaffected |

## Workstream E: browser / installation

Only Brave is installed (no Chrome/Chromium/Edge at standard paths). Brave headless still
crashes its GPU process (no DOM, including about:blank, multiple flag sets across stages
3-7; not retried blindly here). Playwright MCP assessed: it requires a Chrome install at
the standard path (absent) - installing one was not authorized. Sentry MCP is authenticated
to an unrelated organization account, and the BMD codebase contains no Sentry DSN/integration
(grep: 0 hits), so there is no project error data to inspect. The native host remains
removed per user instruction; reinstall procedure is documented in the stage-6 addendum.
Status: **not live-verified**; mocked suites (85 passing) + real helper-path runs are the evidence.

## Performance

600-track evaluation: 754 s total including the replica scoring pass (~1.26 s/track mean,
median 1.33 s, max 2.3 s; production-only path is roughly half that, consistent with the
stage-3 reference of 0.68 s analysis on a 2-minute excerpt). 370 s track: decode 0.23 s,
analysis 0.73 s - unchanged from stage 3. No decode failures in 600 (one initially corrupt
zip download was re-fetched cleanly; see reproducibility note).

## Regression status

Audit 48/52 + 36/36; test_app 85/85 (3 new reliability tests; pinned tools via
BMD_TEST_TOOLS from .release-cache - without them, missing-tool skips/failures only);
test_beat_tracker 7/7; test_timbre 5/5; check_extension clean; test_release 1 pre-existing
failure (root README gate). Experimental isolation re-verified via Serena (no production
references to beat_tracker/timbre; flux remains an experiment script only).

## Modified files (stage 8)

- `app/helper/audio_core.py` - decode_segments OSError hardening only (fallback decode
  returns [] instead of propagating a missing-executable error).
- `tests/test_app.py` - 3 reliability tests (missing executables, ffprobe fallback,
  partial segmented decode).
- `BPM_KEY_AUDIT.md` - this addendum. Generated data (outside repo):
  `/tmp/audit/giantsteps/results600.{csv,json}`, `/tmp/audit/real/bpm_report_rows.json`,
  evaluation scripts in `/tmp/audit/gs_full_eval.py`, `/tmp/audit/bpm_report_eval.py`.

## Stage 9 recommendations (evidence-supported only)
1. Key: a full-600 GiantSteps run now exists as the frozen baseline; any threshold change
   needs an independent holdout (e.g. split the 600 by track id hash, tune on one half,
   confirm on the other) - the simulation above shows the trade-offs but selecting on the
   full set would be fitting to the benchmark.
2. BPM octave convention remains the dominant real-world error (30 double + 8 half of 100);
   stages 2-6 exhausted envelope/flux/band/timbre/metrical features at current precision.
   Structured contested reporting is the correct product surface.
3. Reinstall + live-browser verification once a working headless Chromium exists.

---

# Stage 9 addendum — independent validation, release-test repair, release readiness

## Workstream A: GiantSteps+ split-sample threshold validation (production untouched)

Frozen baseline = stage-8 full-600 results (results600.{csv,json}, preserved and copied
into `evaluations/` in this repo together with the split manifest). Deterministic
stratified split: seed 20261209, strata = (first reference mode, Beatport genre),
shuffled within strata and alternated - tuning 316 tracks, confirmation 284, manifest at
`evaluations/giantsteps_split.json`. This is an internal holdout within one dataset, not
external validation.

Selection criteria were fixed before confirmation: a candidate must improve tuning
correct count by >= 3 tracks, lose <= 3 precision points, keep coverage >= 35%, and not
collapse any mode subgroup (n>=25) by > 15 coverage points. Seven one-at-a-time variants
were tried on tuning only; margin 0.03 was the sole selectable candidate
(tuning: 91 correct vs production 81, precision 54.5% vs 54.7%, coverage 52.8% vs 46.8%).

Single confirmation evaluation (margin 0.03 vs production, untouched half):
correct 67 vs 67, precision 50.0% vs 51.9%, coverage 47.2% vs 45.4% - **no improvement;
candidate rejected**. Per-mode: major 13/18 vs 13/16 answered (same correct), minor
54/110 vs 54/107 (same correct), modal/other 0 both. Production thresholds unchanged;
no threshold change is proposed. Reproducing the stage-8 60-track sample inside the full
run gives 20 exact / 29 refused (stage 7 recorded 14/37; 8 tracks flipped refused ->
answered with strong margins; audio files byte-identical and rerun reproduces the
stage-8 answers - the stage-7 sample run was likely affected by transient decode
failures from reused first-pass extractions; the 600-track baseline supersedes it).

## Workstream B: release-test failure resolved

Root cause (two compounding test defects, README and release script both correct):
`test_every_version_statement_is_checked`'s root-README subtest (1) replaced the first
occurrence of the version string in README.md - the download heading at line 9 - instead
of the line-150 statement `This tree is version X` that `check_versions` actually reads,
and (2) wrote the edited copy with `path.write_text`, which on Windows emits CRLF, so the
payload CR gate fired before the version gate could be exercised. The test's own `edit()`
helper already documented and avoided exactly this trap; the inline subtests bypassed it.
Fix (tests/test_release.py only): statement-specific replacement and LF-byte writes
(`write_bytes` with CRLF normalization, byte-exact restores from ROOT) in all affected
inline subtests. The gate is now genuinely exercised - stricter, not weaker.
Result: `test_release.py` 50 ran, OK (10 skipped for missing optional tooling as designed).

## Workstream C: browser environment

Only Brave is installed (no Chrome/Chromium/Edge at standard paths; `ms-playwright` cache
absent). Brave headless still fails to produce a DOM (GPU process crash, stages 3-8 attempts
including --single-process). Playwright MCP requires a Chrome install at the standard path
(absent; installing was not authorized). Sentry MCP is authenticated to an unrelated
organization and BMD contains no Sentry integration (grep: no DSN/code), so there is no
project error data to inspect. The native messaging host remains removed per user
instruction and was not reinstalled. Classification: **blocked by environment** - no live
verification claim. Manual procedure preserved in the stage-6 addendum.

## Workstream D: packaging / dependency / security audit

- Scratch build (`build_release.py --out /tmp/audit/build-test --online-only`): all release
  gates pass on the current tree; build then stops at the documented "Zig was not found"
  step (test_clean_tree expects exactly this without a compiler). Partial artifacts written
  before that step are clean: extension zip has manifest at root, Application.zip contains
  31 payload files, zero __pycache__/debris (gate enforces this; note the build itself
  must run with PYTHONDONTWRITEBYTECODE=1, and -I isolated mode ignores that variable -
  both observed during this audit).
- Dependencies: only pinned tools in tools.lock.json (python 3.12.10, yt-dlp, deno, ffmpeg,
  zig 0.14.1 for the launcher build) - all SHA-256 pinned, verified at install. Runtime is
  stdlib-only Python; no new dependencies were added in stages 7-9.
- Secrets scan over app/scripts/tests: no credentials found (only URL username/password
  validation code and one installer legacy-token filename string). .gitignore covers
  dist/, caches, .env, keys/certs, db debris. No /tmp/audit evaluation data in the repo
  except the intentional `evaluations/` manifests/results (CC-BY-SA dataset outputs:
  split manifest + per-track result tables referencing the public Zenodo record).
- README review: detection claims were modest and accurate; added an append-only
  limitations paragraph (octave ambiguity, confidence-is-not-a-probability, GiantSteps+
  measured rates, refusal behaviour) without altering existing text. License section
  already honestly states no license file exists yet.

## Regression status

Audit 48/52 BPM, 36/36 key; test_app 85/85; test_beat_tracker 7/7; test_timbre 5/5;
check_extension clean; test_release OK (50 ran, 10 skipped) - the stage-1..8 pre-existing
failure is resolved. Without BMD_TEST_TOOLS the media-dependent tests skip/fail on missing
executables only (environmental, recorded). Serena re-verified experimental isolation
(no production references to beat_tracker/timbre; flux remains a test script).

## Performance

Stage-8 measurements stand (600-track evaluation 754 s incl. replica scoring; production
path ~0.6-0.7 s/track; 370 s track decode 0.23 s + analysis 0.73 s). No stage-9 changes
affect runtime paths except OSError guards (negligible).

## Modified files (stage 9)

- `tests/test_release.py` - root-cause fix in version-statement subtests (LF writes,
  statement-specific replacement). Test now exercises the gate it names.
- `app/helper/audio_core.py` - decode_segments OSError hardening (stage 8, verified here).
- `README.md` - append-only detection-limitations paragraph (user content preserved).
- `RELEASE_NOTES.md` (new) - release-notes draft for maintainer review; not published.
- `evaluations/giantsteps_split.json`, `evaluations/giantsteps_results600.{csv,json}` (new)
  - split manifest + preserved stage-8 baseline data.
- `BPM_KEY_AUDIT.md` - this addendum.

## Remaining release blockers / limitations

1. No LICENSE file (maintainer decision required before public release; README states this).
2. Live-browser verification outstanding (environment-blocked; procedure documented).
3. Installers unsigned; SmartScreen behaviour unverified (already documented in README).
4. Full release build requires Zig 0.14.x in the environment (documented; gates pass without it).
5. Real-world detection limits measured in stage 8 (key 24.7% exact / 53.8% refused on
   GiantSteps+; BPM octave ambiguity) - documented in README and RELEASE_NOTES draft.

## Stage 10 recommendations (evidence-supported only)

1. Maintainer adds a LICENSE and decides on code signing; then rebuild, reinstall, and run
   the documented live-browser verification procedure.
2. Any future key-threshold change must pass an independent holdout (the stage-9 protocol
   stands as the template; margin 0.03 was rejected on confirmation).
3. No further detection-algorithm stages are justified by current evidence - five feature
   families (envelope, flux, bands, metrical DP, timbre) all plateau at the same octave
   ambiguity on real data.
