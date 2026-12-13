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

# Stage 8 addendum (2026-12-10) — Serena reset, Stage-7 verification, confirmation-241, E1 INTEGRATED

Scope note: stage numbering here follows the tasking stage ("Stage 8"); the
addenda above (Stages 8/9 in their own numbering) are preserved unchanged.
All measurements below with prefix "S8-" are new this session.

## Serena MCP reset (Phase 0)

- Diagnosis: user config `~/.zcode/cli/config.json` → `mcp.servers.serena`
  = `{"type":"http","url":"http://127.0.0.1:9121/mcp","isolation":"workspace"}`
  was intact, but no Serena process was listening (port 9121 refused; session
  error `ERA_NEGOTIATION_FAILED`). No stale/duplicated Serena instance existed
  (only the running BMD app's own Python, left untouched).
- Action: started the configured server fresh from the repo directory with
  the previously documented command
  (`serena start-mcp-server --transport streamable-http --port 9121 --context=zcode --project-from-cwd`,
  WinGet uv dir + `~/bin` on PATH). `.serena/` project data, memories and
  caches were preserved untouched.
- Verified live via the MCP HTTP interface (`initial_instructions` +
  `serena_repl` `s.` facades): project `BMD-main-final` active; language
  servers python, typescript, cpp, csharp, powershell all ready; symbol
  overview (`bpm_experiment.py`), `find_symbol detect_bpm`,
  `find_referencing_symbols bpm_from_segments` (correctly resolves to
  `helper.py:32,727`) and `search_for_pattern E1_PRIOR_RATIO_MIN` all succeed.
  Note: the session that launched during Serena's downtime cannot gain Serena
  tools retroactively; a new session picks them up natively now that :9121
  listens.

## Repository baseline (verified, not assumed)

- HEAD `9416491` "feat(key): integrate HPCP+EDMA key detection with KK
  fallback" on `main` (Stage-7's `e6d19c8` 2.7.0 release is an ancestor).
- Working tree dirty and preserved: 10 modified tracked files (incl.
  `helper.py` URL-query stripping in error text — unrelated to BPM/key paths)
  plus the untracked Stage-5–9 evidence set (`bpm_experiment.py`,
  `evaluations/stage5..9-*`, annotation HTML tools, stage benchmark scripts).
- `app/helper/audio_core.py` was byte-identical to HEAD at session start
  (`git diff` empty) — the Stage-7 "production unchanged" claim held until
  the E1 integration below.

## Stage-7 claim verification (S8 recomputation)

| Claim | S8 verdict |
|---|---|
| E1 validation 27 gained / 0 lost, CI [18, 37] | **Confirmed** — recomputed from the frozen validation-230 artifact with `tests/stage8_e1_recompute.py` (new, repo-committed): swapped 27, gained 27, lost 0, bootstrap CI [18, 37] |
| 61.7% → 73.5% exact | **Confirmed** as 61.74% → 73.48% of 230 artifact rows (142 → 169; 228 rows scored, 2 unscored). Citation defect (as recorded then): these percentages live only in the Detection Stage 6 record summarised in `docs/history/DEVELOPMENT-HISTORY.md` §1; the Stage 7 report summarised there never mentions E1 |
| 34 experimental tests | **Stale** — `tests/test_bpm_e1_candidate.py` now contains 35 tests, all passing |
| Production unchanged by E1 | **Confirmed** at session start (above) |
| Human annotations 0/200 | **Still exactly 0/200** — `evaluations/stage9-annotation-progress.json`: 0 annotated, 0 calibration, 0 adjudications; detector-vs-human evaluation remains `not_run` in every stage artifact. All progress since Stage 7 is tooling (schema, blind UI, agreement/adjudication code), no labels |
| Gains reproducible from repo alone | **Was false** (artifacts only in `%TEMP%`); fixed this stage: `tests/stage8_e1_recompute.py` + committed confirmation artifact (below) |

## Confirmation-241 — the untouched partition, run once (S8)

The Stage-7 confirmation partition (241 tracks, never used for any tuning)
was evaluated exactly once with the official harness
(`tests/stage7_benchmark.py --partition confirmation --confirm-holdout`,
frozen production variants; output `evaluations/stage8-confirmation241.json`,
marker `evaluations/stage7-confirmation-evaluated.marker` now present, so the
guard refuses any second pass). Process note, for the record: the first
attempt aborted on track 1 (no NumPy in the system Python; zero tracks
scored, marker written by the harness removed before rerun). The successful
run used a scratch venv built from the lock-pinned NumPy 2.5.5 wheel in
`.release-cache` (SHA-256 `919eb420…` verified against `tools.lock.json`);
wall time 496 s.

BPM (store BPM ground truth; exact = rounds to same integer):

- Production (pre-E1): **53.5%** (129/241)
- With E1 post-hoc: **63.5%** (153/241); swapped 24, **gained 24, lost 0**;
  paired-bootstrap 95% CI for the delta **[15, 33]** (excludes 0)
- Primary-or-alt ceiling: 74.7%

Key (frozen SHIP = HPCP+EDMA primary; exact/precision/coverage):

| Variant | vs keys_txt (analyst) | vs store_meta (Beatport) |
|---|---|---|
| SHIP (production) | 27.4% / 36.7% / 74.7% | 16.6% / 22.2% / 74.7% |
| KK fallback | 7.9% / 18.3% / 43.1% | 9.5% / 22.1% / 43.1% |
| POOL_MEAN (working-tree exp.) | 24.9% / 36.6% / 68.0% | 14.9% / 21.9% / 68.0% |
| POOL_MED (working-tree exp.) | 24.5% / 35.1% / 69.7% | 14.5% / 20.8% / 69.7% |

Findings: (1) the shipped HPCP+EDMA choice is vindicated on a fresh partition
(KK is far worse); (2) multi-stretch pooling is **worse than SHIP on both
label tiers** — do not promote it (the GiantSteps holdout was already spent,
so confirmation was the only clean arbiter, and it says no); (3) written key
tags still disagree with the analyst tier roughly 2 times in 3 where answered
(precision 36.7%), and the two label tiers disagree with each other on ~99%
of tracks verbatim — real-world key accuracy remains label-tier-bound, not
algorithm-bound, until humans annotate.

## E1 decision: INTEGRATE (evidence-supported)

Combined store-BPM evidence across four disjoint sets — tuning 22/0,
dev 18/0, validation-230 27/0 (CI [18,37]), confirmation-241 24/0
(CI [15,33]): **91 gained / 0 lost**, every CI excludes 0, mechanism narrow
(aggregate `half-time` bucket only, prior-ratio ≥ 1.4, DnB sentinel protected),
idempotent, refusal-preserving. Integrated minimally this stage:

- `audio_core._tempo_prior` (existing) + new `E1_PRIOR_RATIO_MIN = 1.4` and
  `_apply_e1_swap(detail)`; applied post-hoc in `bpm_from_segments()` and
  `detect_bpm_detailed()` only. `_aggregate_windows` internals untouched.
  `candidates`/`confidence`/`ambiguity` preserved exactly as in the frozen
  experiment; `e1_applied`/`e1_original_bpm` markers added.
- `bpm_experiment.py` retained unchanged as the frozen reference (header
  updated only); still payload-excluded.
- Equivalence proof (S8): integrated `_apply_e1_swap` matches frozen
  `apply_e1` on all 241 confirmation-row details (0 mismatches) and on
  synthetic edge cases (DnB 175/88 sentinel, double-time bucket, None BPMs,
  idempotence).

Residual, explicitly unclaimed: all gains are vs Beatport **store** BPM
convention. Perceived-tempo effect in halftime-feel genres is unknown with
0/200 human annotations; a genuine ≥ ~182 BPM primary inside the `half-time`
bucket can still be wrongly swapped. All four store-BPM partitions are now
spent — any further threshold tuning requires new labelled material (the
200-track human pass first, or a fresh corpus).

## Key detector status (no change this stage)

Production since `9416491`: HPCP chroma (first stretch, first 60 s) scored
against EDMA profiles with refusal gates (tonic margin 0.05, mode gap 0.015,
min fit 0.45), Goertzel+KK fallback only when NumPy/HPCP unavailable; an HPCP
refusal is final. Structural limits re-confirmed: first-stretch-only hearing
(intro-heavy openings), ~25% refusal dominated by tonic margin (relative
major/minor), no shipped tuning correction, entropy computed-not-gated,
strictly major/minor output (modal material forced into the 24-key space).
No key change is justified by this stage's evidence (see pooling verdict).

## Annotation / Phase 4 state

Still 0/200, 0 calibration, 0 adjudications — the binding constraint on every
future accuracy claim. The prepared workflow is complete and needs only
humans: serve `tests/` locally, open `tests/stage8_annotate.html` (blind,
12-track calibration, `cannot_determine`/`atonal`/`ambiguous` are valid
answers), export JSON per annotator, import/adjudicate via
`tests/stage9_agreement.py` (agreement refuses below 10 paired tracks;
original annotations always preserved). Ground truth must not be fabricated
to fill it.

## Regression status (S8, post-integration)

- Full Python suite: **479 tests OK (20 skipped)** — identical pass profile
  to pre-integration run; `test_bpm_e1_candidate` 35/35, `test_app` 106/106.
- Standalone `tests/audit_bpm_key.py`: BPM 48/52, key 36/36 — unchanged.
- No production file other than `audio_core.py` (E1 swap) and the
  `bpm_experiment.py` header was modified. `helper.py` call site unchanged;
  it consumes the swapped `detail['bpm']` transparently.

## Modified files (this stage)

- `app/helper/audio_core.py` — E1 integration (`_apply_e1_swap`, both wrappers).
- `app/helper/bpm_experiment.py` — header note only (rule unchanged).
- `tests/stage8_e1_recompute.py` (new) — repo-local E1 recomputation.
- `evaluations/stage8-confirmation241.json` (new) — frozen confirmation output.
- `evaluations/stage7-confirmation-evaluated.marker` (new) — harness guard.
- `BPM_KEY_AUDIT.md` — this addendum.

## Remaining weaknesses / next stage (evidence-supported only)

1. **Human annotation is the critical path.** Until the 200-track blind pass
   exists, key accuracy is tier-bound and E1's perceived-tempo sign is
   unproven. Staff the prepared annotator workflow; do not fabricate labels.
2. All store-BPM partitions (dev/validation/confirmation) and the GiantSteps
   holdout are spent. Further BPM/key threshold work needs new labelled data;
   re-tuning on these sets would invalidate every number above.
3. Key: precision where answered (36.7% vs analyst tier) and first-stretch
   hearing are the honest limits; pooling is rejected on confirmation
   evidence — a pooling retry would need a fresh holdout and a reason the
   confirmation regression would not recur.
4. BPM residual risk: genuine fast primaries (≥ ~182 BPM) classified
   `half-time` will be swapped upward; halftime-feel genres (DnB/halftime)
   are the population to watch first once human labels exist.

---

# Stage 9 (human ground truth) addendum — 2026-12-10

*Validation/evidence stage. No detector tuning, no fabricated labels, no
commits. Naming note: an earlier, unrelated "Stage 9 addendum" (release
readiness) exists above in this file; this addendum is the human-annotation
stage and preserves that history unchanged.*

## Starting state (verified, not assumed)

- HEAD `9416491` (`feat(key): integrate HPCP+EDMA key detection…`) on `main`;
  working tree carries the uncommitted Stage 6–8 changes (incl. E1 in
  `audio_core.py`, `bpm_experiment.py`, stage6/7/8 benchmark+annotation
  tooling) — nothing was discarded or reset.
- Serena: the in-app MCP connector failed negotiation this session, but the
  Serena server at `127.0.0.1:9121` is healthy and was used directly over
  HTTP (project `BMD-main-final` active; Python LS symbol lookup for
  `_apply_e1_swap` at `audio_core.py:352`; memory list/read verified). No
  restart was needed. Context7/Sentry/GitHub MCP were not needed.
- E1 recomputed independently from the frozen artifact
  (`tests/stage8_e1_recompute.py evaluations/stage8-confirmation241.json`):
  241 rows, 129 → 153 exact (53.5% → 63.5%), swapped 24, gained 24, lost 0,
  bootstrap CI [15, 33] — matches the Stage 8 claims. Synthetic audit
  (`tests/audit_bpm_key.py`): BPM 48/52, key 36/36, unchanged.
- Annotation counts at stage start: **0/200 tracks, 0 records, 0 calibration,
  0 adjudications** (`evaluations/stage9-annotation-progress.json`). A prior
  Stage 9 attempt (`docs/history/DEVELOPMENT-HISTORY.md`, stage9-*.json snapshots) existed
  but its "production diff empty / 426 tests" claims do not match the current
  tree; see the verification addendum appended there.

## What was missing (found by tracing data-prep → UI → agreement → adjudication)

1. **No store-vs-perceived separation in the annotation record.** `primary_bpm`
   conflated the two Stage 9 targets, so detector-vs-human evaluation could
   not answer Phase 4. Fixed (optional, backward-compatible):
   `bpm.store_convention_bpm` in the blind UI, schema
   (`stage8-annotation-schema.json`), and guidelines §12
   (`STAGE8_ANNOTATION_GUIDELINES.md`). Missing stays missing; never derived.
2. **No adjudication code.** The UI panel saved adjudications, but nothing
   validated them (existence of referenced originals, reasoning,
   consensus/unresolved consistency) or summarised them reproducibly. Added
   `tests/stage9_adjudication.py` (originals preserved by construction) +
   adjudication schema; UI now records `unresolved` + `confidence`.
3. **No detector-vs-human evaluation code.** `stage8_benchmark.evaluate_human`
   was a pending-stub. Added `tests/stage9_human_evaluation.py`: resolves GT
   (adjudicated > single > unanimous-within-2%; half/double splits excluded
   as ambiguous, never folded), then scores BPM against perceived and
   store-convention targets **separately** (exact, ±2%/±5%, half/double
   errors, MAE/median, seeded bootstrap CI, coverage, by-genre) and key
   (exact/pitch-class/mode, coverage, precision). Pending guard preserved.
4. **stage9-*.json were hand-written snapshots.** Added
   `tests/stage9_closeout.py` regenerating progress/agreement/adjudication/
   detector-evaluation artifacts from annotation files (confirmation and
   unknown tracks rejected via the sampling manifest). Regenerated with zero
   inputs: semantics identical to the prior snapshots (0 records; agreement
   `insufficient_paired_annotations`; evaluation `pending_human_annotations`;
   additive keys only).
5. **HTML defects:** Prev/Next in calibration mode bounded by the wrong list;
   revisiting an annotated track showed blank defaults (risk of overwriting
   with defaults); main entries have no `file` field (audio only loadable via
   the file picker). Fixed all three (`<track_id>.mp3` fallback pinned against
   the corpus manifest by test — 200/200 match).
6. **Weak record validation:** BPM/confidence ranges, `saw_reference_labels`,
   completed-record timestamps, and status enum now enforced in
   `validate_record` (schema-aligned, backward-compatible).

## Results

- **Human annotations: still 0/200.** No annotators exist in this
  environment and none were simulated. Calibration completions 0,
  adjudications 0, inter-annotator agreement: not computable (0 paired
  tracks; tooling correctly refuses below 10). Every human-dependent number
  remains explicitly pending — this stage could not change that.
- Detector-vs-human results: **none reported**, by design (no human labels).
  The prior 219-track parallel-tier disagreement analysis (analyst-minor vs
  store-major, one-directional) stands as documented in
  `docs/history/DEVELOPMENT-HISTORY.md`; it is a label-convention question only the pending
  human pass can adjudicate per track.
- Tests (this stage): `test_stage9.py` 19 new units OK (validation,
  adjudication preservation/consistency, GT resolution incl. half/double
  non-folding, separate perceived/store metrics, refusal handling, closeout
  zero-state, HTML/file-naming pins). Full Python suite: **498 OK
  (15 skipped)** — the 479-run Stage 8 baseline plus the 19 new units;
  skip-count delta is environment tooling (this venv has the pinned NumPy).
  JS suite: 135/135 pass. Browser smoke (Playwright, local server): blind UI
  loads, new store/adjudication fields render, session start works, no new
  console errors (1 pre-existing favicon 404). Targeted Stage 8 suites
  re-verified: test_stage8 15 OK, test_bpm_e1_candidate 35 OK,
  test_agreement_pins 3 OK.
- Production code changed by this stage: **none** (`audio_core.py` E1 and the
  shipped key detector untouched; `_aggregate_windows` untouched;
  `bpm_experiment.py` untouched). Confirmation partition (241) untouched;
  no tuning against any spent partition.

## Reproduction

```
python tests/stage9_closeout.py                                # zero-input pending artifacts
python tests/stage9_closeout.py --annotations A.json B.json \
    --adjudications adj.json --detector-rows <stage7-artifact.json>
python tests/stage9_agreement.py --annotations A.json B.json \
    --corpus-manifest evaluations/stage7-corpus-manifest.json --out report.json
python tests/stage9_human_evaluation.py --detector-rows <artifact.json> \
    --annotations A.json B.json --adjudications adj.json --out eval.json
```

## Remaining work (Stage 10 direction)

1. **The human pass itself** (unchanged critical path): calibration (12
   Tier-S) → two independent annotators × 200 → agreement report →
   adjudication → tier qualification → detector-vs-human evaluation with the
   tools above. Serve `tests/` locally and open `stage8_annotate.html`;
   audio is `<track_id>.mp3` in the corpus dir or via the file picker.
2. Only then: perceived-tempo sign of E1 (esp. DnB/halftime), key
   tier-convention resolution, and any genre claims (current sampling has
   15 genres × 6–17 tracks — thin cells; no per-genre claims until labelled).
3. Known residuals carried over: modal coverage target unmet by source
   labels (11 tracks vs ≥40); key precision is label-tier-bound; all store-BPM
   partitions and the GiantSteps holdout remain spent.

---

# Stage 10 addendum — annotation execution preparation (2026-12-10)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Execution plan:
`evaluations/STAGE10_ANNOTATION_PLAN.md`. No detector tuning; no production
code changed; no human annotations fabricated or simulated as data.*

## Verified starting state

- HEAD `9416491`; Stage 6–9 working tree preserved. Annotation exports
  searched in repo/Downloads/`%TEMP%`: only synthetic smoke fixtures
  (`smoke-annotator`/`smoke-B`/`adj-1`, earlier tooling tests) — not human
  data, never counted. Progress at start: 0/200.
- E1 intact and recomputed (129→153, 24/0, CI [15,33]); key detector untouched.
- Serena used over HTTP MCP (initialize + initial_instructions + repl symbol
  lookups: `detect_bpm_detailed` audio_core.py:788, `_apply_e1_swap` :352);
  in-app connector unavailable. Playwright used for UI smoke.
- Calibration audio exists only at `%TEMP%\bmd-stage6-corpus\s6-*.wav`
  (outside repo) — coordinator prerequisite documented in the plan.

## Added this stage (execution readiness, not algorithm work)

- `evaluations/STAGE10_ANNOTATION_PLAN.md` — roles (annotator A/B +
  adjudicator + coordinator), workload (~10–20 h/annotator over ~19.9 h of
  audio + calibration), setup/launch steps, independence rules, backup cadence.
- `tests/stage10_calibration.py` — objective gate for the 12 Tier-S tracks
  (PASS: ≥11 completed, ≥10 BPM within 2%, ≥10 tonic, ≥9 mode). Known limit:
  Tier-S answers have no store BPM / modal keys, so those judgements gate via
  main-batch agreement instead.
- `guideline_version` (`bmd-annotation-guidelines-v2`) stamped by the blind
  UI on annotations and adjudications; schema + validation support;
  backward-compatible. Guidelines header versioned; store-field cross-ref
  corrected to §12.
- `tests/stage10_ingest.py` — SHA-256-named, never-overwrite backups into
  `evaluations/annotations-inbox/` + append-only ingest manifest; invalid
  records counted, never edited; re-ingest idempotent.
- Closeout progress: `tracks_requiring_adjudication` +
  `tracks_fully_adjudicated` added (0/1/2+ counts retained).

## Results — software vs human work (kept separate)

- Software completed: above, plus a synthetic 12-track end-to-end dry run
  (agreement `double` bands → adjudication → perceived/store metrics computed
  separately) and a Playwright smoke (session start, calibration toggle,
  resume-after-reload; no new console errors).
- Human work completed: **none** — calibration 0/12 per annotator,
  annotations 0/400 required records, adjudications 0.
- Evaluation results available: **none vs human labels** (correctly gated:
  agreement `insufficient_paired_annotations`, detector evaluation
  `pending_human_annotations`). E1's perceived-tempo effect remains unproven;
  the 219-track parallel-tier split remains unadjudicated.
- Representativeness: genre cells 6–17 (DnB 14) → no genre claims; modal
  flavour in the 200 = 2 tracks (corpus 11 vs ≥40 target) → modal evaluation
  not supportable from this batch. Extension-batch path documented (339
  unselected dev+validation tracks; original 200 preserved).

## Regression status (Stage 10)

- `test_stage10.py`: 11 new units OK (calibration gate, guideline version,
  ingest backup/dedupe/invalid-counting, progress categories, synthetic E2E).
- Full Python suite: **509 OK (15 skipped)** (Stage 9's 498 + 11).
- JS suite: **135/135 pass**. Playwright annotation-UI smoke: pass.

## Remaining (Stage 11 direction)

Staff the human pass per the plan: coordinator setup → calibration PASS ×2 →
batch-1/batch-2 independent annotation (400 records) → ingest → agreement →
adjudication → separated detector-vs-human evaluation. No algorithm changes
until adjudicated human evidence exists.

---

# Stage 11 addendum — persistent campaign workspace (2026-12-10)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. No detector tuning; no production code
changed; no human annotations fabricated. Human count remains 0/200 — the
campaign is staged and documented, not staffed.*

## Persistent audio (the Stage 10 %TEMP% risk, closed)

`tests/stage11_workspace.py` stages campaign audio to durable locations with
SHA-256 verification at source, destination, and against the manifests
(sources in `%TEMP%` read-only, never moved/deleted):

- Calibration: 12/12 WAVs staged → `evaluations/annotation_campaign/calibration/`
  (~8.5 MB, in repo); manifests 3/3 snapshotted → `annotation_campaign/manifests/`.
- Main batch: 200/200 MP3s staged → `../annotation_campaign/audio/` (sibling of
  the repo, deliberately not in git; 278 MB). Every staged file's hash equals
  its sampling-manifest `audio_sha256`.
- Second full run: 212/212 `verified` (idempotent; conflicts/corruption are
  reported, never overwritten — unit-tested). Evidence:
  `evaluations/annotation_campaign/reports/integrity-report.json`.

## Campaign readiness (documented, not yet human-executed)

- `evaluations/annotation_campaign/README.md`: roles/independence (A ≠ B ≠
  adjudicator for own tracks; <3 people ⇒ no independence claims), separate
  sessions, launch steps for the persistent workspace, calibration gate +
  retest policy (one retest ≥7 days, both attempts preserved and flagged;
  second FAIL = not qualified), pilot definition (first 10 batch-1 tracks:
  103857, 997069, 6235742, 4299047, 868240, 2047805, 3139360, 5622199,
  4510650, 4805277), stop/rollback procedure, ingest cadence.

## Results separation

- Software/workspace completed: above + Serena HTTP verification
  (`detect_key_segments` lookup) + Playwright UI smoke pass.
- Human work completed: **none** — calibration 0, pilot 0, main records 0/400,
  adjudications 0, paired tracks 0.
- Evaluation vs humans: still `pending_human_annotations` (agreement guard
  active). No perceived/store/key human numbers claimed. Limitations carried
  forward unchanged (219-track tier split; modal 2-in-200; genre cells 6–17).

## Regression status (Stage 11)

- `test_stage11.py`: 6 new units OK (staging/verify/missing/corrupt/conflict).
- Full Python suite: **515 OK (15 skipped)** (Stage 10's 509 + 6).
- JS suite: **135/135 pass**. Playwright smoke: pass.

## Remaining (Stage 12 direction)

Recruit coordinator + A + B + adjudicator; calibration PASS ×2; 10-track
paired pilot with quality-reviewed agreement; then the 400-record campaign
with per-session ingest. No algorithm changes until adjudicated human
evidence exists.

*Stage 11 re-issue verification (2026-12-10): workspace re-run 212/212
`verified`; UI served from the persistent audio sibling dir (page + MP3
HTTP 200, Playwright load OK); Serena references confirm
`bpm_from_segments` → `helper.py:727`; targeted suites 6+11+19+15 OK;
full Python **515 OK (15 skipped)**, JS 135/135. Human progress unchanged
(0/200): Stage 11 status **BLOCKED on human availability** — see the
re-issue addendum in `docs/history/DEVELOPMENT-HISTORY.md`. Stages 12–17 not begun.*

---

# Phase 12 addendum — evidence-first detection optimization (2026-12-10)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. No threshold tuning (all real-audio
partitions spent; human labels 0/200); `_aggregate_windows`, E1, EDMA gates,
and `bpm_experiment.py` untouched. No commits made (see report).*

## Implemented (production, `audio_core.py` only)

1. **Non-finite robustness (probe-evidenced bug fix).** One `Inf` sample
   crashed BPM (`ZeroDivisionError` in aggregate cluster weight; helper's
   blanket except would drop both tags) and `detect_bpm_detailed` crashed on
   NumPy-array input (`if not samples`). Key fallback scored overflow garbage
   into arbitrary keys. Fix: `_all_finite()` guard — `_detect_window` returns
   `None` (window unreadable, others still count), `detect_key_segments`
   drops non-finite segments (`None` if none remain), array-safe `len()`
   guards. Refusal semantics preserved everywhere.
2. **Camelot metadata (additive).** `camelot_key()` with canonical wheel
   tables; emitted as extra `camelot` field beside unchanged
   `TKEY`/`INITIALKEY` (ffmpeg path + WAV `TXXX` mirror). Strict parsing,
   `None` on anything the detectors don't emit.

## Investigated and rejected/deferred

- BPM threshold/genre tuning: would tune on spent partitions or the
  synthetic generator — rejected. E1 fast-primary (≥~182 BPM half-time
  bucket) swap risk stands as documented.
- Confidence recalibration: 52 synthetic cases + 0 human labels cannot
  calibrate production confidence — deferred to human data.
- Key pooling / first-stretch changes: pooling previously rejected on
  confirmation evidence; not revisited without new legitimate evidence.
- BPM+key fusion: audit case sets disjoint; only joined real rows are the
  spent confirmation-241 — fitting there is forbidden tuning. Rejected.

## Before/after

- Synthetic audit: BPM 48/52, key 36/36 — **identical case-for-case**
  (excluding `secs` timing). E1 recompute identical (129→153, 24/0, [15,33]).
- Inf BPM: crash → clean refusal. Array BPM: crash → correct. Camelot: absent → additive.
- Perf (60 s @8 kHz): BPM 0.284→0.270 s, key 0.232→0.249 s (noise; guard is free).

## Regression status (Phase 12)

- `test_phase12.py`: 13 new units OK. `test_bpm_e1_candidate` 35 OK,
  `test_app` 106 OK.
- Full Python suite: **528 OK (15 skipped)** (515 + 13). JS: **135/135 pass**.

## Remaining

Human labels (0/200) gate every real accuracy claim; confidence calibration,
fusion, and key-hearing experiments become legitimate only against the
adjudicated human set. Recommended Phase 13: staff the human campaign
(Stage 11 plan), then evaluate — cleanup/modularization after evidence.

---

# Phase 13 addendum — measured cleanup, no behaviour change (2026-12-10)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Phase 14 proposal appended to
`ARCHITECTURE.md`. No detector thresholds/algorithms changed; no commits.*

## Implemented

1. **Compact decode storage.** `decode_mono`/`decode_window` now return
   float32 `array('f')` (values identical to the old unpacked tuples):
   30 s decode memory ~7.7 MB (tuple pointers + float objects) → 0.96 MB.
   Array-safe `len()` guards in `decode_segments` (truthiness would have
   raised on arrays — same bug class as Phase 12).
2. **Faster finite scan.** `_all_finite` via `all(map(math.isfinite, ...))`:
   24–29 ms → 6.6–7.1 ms per 60 s scan, semantics unchanged.
3. **Dead import removed** (`decode_mono` in `helper.py`; zero references —
   the documented re-export is only `SUPPORTED_FORMATS` for native_host).

## Audited and deliberately kept

- No dead production code (all candidates reference-checked via Serena/grep;
  `detect_key`/`decode_window` have live test/audit consumers).
- `_strip_url_queries` ×2 and EDMA profiles ×2: deliberate payload/research
  isolation, test-pinned (`test_agreement_pins`), not deduped.
- Research modules stay payload-excluded evidence, per `build_release.py`.
- Ruff not run (not installed/pinned in this env) — recorded as debt.

## Equivalence evidence

- Synthetic audit: 48/52 BPM + 36/36 key, **identical to Phase 12**
  case-for-case (excluding `secs`). Detector outputs identical on
  array('f') vs tuple inputs. Perf: BPM/key 60 s timings unchanged (noise).
- `test_phase13.py` 6 new OK; `test_phase12` 13 OK; `test_bpm_e1_candidate`
  35 OK; `test_app` 106 OK. Full Python: **534 OK (15 skipped)**. JS: 135/135.

## Remaining debt / Phase 14

Payload-coupled duplication (accepted until packaging changes), incremental
typing only, lint pinning, decode-conversion transient (measured negligible).
Phase 14 proposal (in `ARCHITECTURE.md`): golden fixtures → facade →
portable-subset JS prototype with parity measurement; native host stays
authoritative for final tags.

---

# Phase 14 addendum — shared Audio Core foundation (2026-12-10)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Native host remains authoritative;
no runtime switching; no detector behaviour change. No commits made.*

## Implemented

1. **Golden fixtures (WP1).** 52 deterministic synthetic cases (21 BPM,
   31 key) as 16-bit WAVs + `golden.json` recording generation truth and
   established Python outputs on the exact decoded bytes. Generator:
   `scripts/make_phase14_golden.py`; regeneration pinned byte-for-byte by
   `test_phase14.py` (drift fails loudly; updates are explicit reviews).
2. **Typed facade (WP2/WP3).** `audio_core.analyse_segments()` +
   `TempoDetail`/`AnalysisResult` TypedDicts + `Segment` ownership/error
   contracts; `helper.py` wired through it (same order/semantics). Existing
   public APIs and detector internals untouched. Four `test_app` pipeline
   tests re-pointed to the facade mock seam (assertions unchanged).
3. **Portable JS prototype (WP4/WP5).** `tests/js/audio_core_portable.js`:
   faithful single-window tempogram (full arbitration chain) + Goertzel/KK
   key, incl. Python banker's rounding; zero deps, isolated, not wired into
   the extension. Parity runner `scripts/audio_core_parity.js` →
   `evaluations/audio-core-parity-report.json`.

## Measured parity (synthetic golden set — not real-world accuracy)

- BPM JS vs full Python pipeline: **21/21 exact**; vs generation truth 19/21
  (both misses are Python's own deviations; JS reproduces Python).
- Key JS vs Python fallback: **31/31**; vs Python production HPCP: 31/31;
  vs generation: 31/31. Mean confidence diff (window vs aggregate): 0.0975.
- JS latency: BPM 5.5 ms/case mean, key 22.3 ms/case mean (Node, this machine).
- Documented divergences by design: no aggregation/E1/HPCP in JS; parity on
  harder/real material unproven until human-labelled audio exists (0/200).

## Regression status (Phase 14)

- `test_phase14.py` 5 OK; JS `audio_core_portable.test.js` 6 OK (exact-count
  parity pins — disagreements fail, never tolerance-widened).
- Synthetic audit: 48/52 + 36/36, **identical to Phase 13** case-for-case.
- Full Python: **539 OK (15 skipped)**. JS incl. new file: **141/141 pass**
  (CI + DEVELOPMENT.md commands updated).

## Remaining / Phase 15 direction

Grow golden set with hard cases (tempo change/drift/modal) via the generator
only; re-measure parity on real audio once human labels exist; no browser
authority until multi-window/E1/HPCP parity is demonstrated. Docs/tooling
consolidation (Phase 15 roadmap) can proceed on this stable contract.

---

# Phase 15 addendum — dataset verified, real-audio parity measured, humans still pending (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. No detector changes; no commits.
Human annotations verified fresh: still **0/200** (no inbox/exports anywhere).*

## Dataset preparation (WP2)

- Characterization generated/test-pinned (`scripts/phase15_dataset.py`):
  200 tracks, 16 genres (6–17 each, DnB 14), store-BPM median 128
  (bands <90:15, 90–119:20, 120–139:122, 140–174:40, ≥175:3; one `0`
  missing-sentinel track), ~19.9 h audio; store families 194 major/6 minor
  vs analyst 83/90/2-modal/25-other; modal-flavour tracks = 2.
  Store/analyst labels are strata, not ground truth. Audio stays in the
  persistent sibling dir (hash-verified 212/212), never committed.
- Handbook consolidated (`annotation_campaign/HANDBOOK.md`): guidelines →
  plan → onboarding → schema, calibration/pilot/main cadence, adjudication
  steps, agreement/evaluation commands with denominators and guards.

## Real-audio cross-runtime parity (WP6, labels not required)

First 30 tracks through production decode+facade vs portable JS
(`evaluations/real-audio-parity-report.json`, 0 decode failures):
BPM JS-vs-production 24/30, JS-vs-Python-window 24/30, JS-vs-Python on
identical 30 s input **28/30** — the 2 remaining are Python E1 swaps
(280→140, 184→92; verified `e1_applied`) that JS deliberately omits;
window-level port fidelity is exact on traced cases. Key JS-vs-fallback
**30/30**; JS-vs-production 9/30 (HPCP refusal policy divergence, not port
error). JS ~50 ms/track vs Python ~1705 ms/track (incl. decode). This is
runtime agreement, **not** accuracy vs humans.

## Evaluation status (WP5)

Framework ready (perceived/store separate, ambiguous-split counted not
folded, <10-paired guard); with 0 labels all outputs remain
`pending_human_annotations`. No BPM/key accuracy, agreement, adjudication,
or confidence-calibration result is claimed.

## Regression status (Phase 15)

- `test_phase15.py` 3 OK (characterization incl. zero-sentinel; committed
  report regeneration pin; parity schema).
- Full Python: **542 OK (15 skipped)**. JS: **141/141 pass**.
- Serena HTTP used (facade consumer verified at `helper.py:729`).

## Remaining

Recruit annotators/adjudicator → calibration PASS ×2 → 10-track pilot →
400-record campaign → adjudication → only then human-validated evaluation
and any Phase 16 accuracy work.

---

# Phase 16 addendum — campaign activation prepared, humans still pending (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. No detector changes; no commits.
Human annotations re-verified: still **0/200** (no inbox/exports anywhere).*

## Delivered

- **Recruitment pack** (`evaluations/annotation_campaign/RECRUITMENT.md`):
  coordinator brief, send-ready Annotator A/B briefs, adjudicator brief,
  quality requirements, privacy/data handling (pseudonyms, identity map
  outside repo, local-only audio), session checklists, progress reporting.
  Recruitment itself is external — zero people recruited by the agent.
- **Two-pass calibration (WP2 rule supersedes Stage 11 single-pass):**
  `score_attempts()` in `stage10_calibration.py` scores each submitted file
  as an independent attempt (never merged); qualified iff ≥2 PASS
  (`--require-passes 2` default; thresholds unchanged; retest policy kept).
  Handbook/README updated; interpretation + reveal-contamination caveat
  recorded openly.
- **WP5 investigations** (`scripts/phase16_investigations.py` →
  `evaluations/phase16-investigations.json`) on the 30-track real parity set:
  key HPCP-vs-Goertzel: both-refuse 4, prod-only 9, fallback-only 9,
  both-answer 8 (agree 5/8); BPM production==window 29/30; E1 first-segment
  recount: 2 swaps (997069 260→130, 297608 258→128). All descriptive —
  no labels, no tuning, no promotion.

## Ranked Phase 17 candidates (gate: adjudicated labels required)

1. HPCP-refusal fallback policy (9/30 tracks currently get no key despite a
   fallback answer) — test against adjudicated labels before any policy change.
2. E1 perceived-tempo validation (DnB/halftime subset first).
3. Key confidence calibration (labels required; synthetic fitting rejected).

## Regression status (Phase 16)

- `test_phase16.py` 7 OK (two-pass qualification incl. non-merging;
  investigation aggregations). `test_stage10` 11 OK (scorer compatible).
- Full Python: **549 OK (15 skipped)**. JS: **141/141 pass** (unchanged).

## Remaining

Send RECRUITMENT.md briefs → calibration ×2 annotators ×2 passes → pilot →
400 records → adjudication → separated evaluation. Scientific validation
remains blocked on humans; infrastructure is complete.

---

# Phase 17 addendum — HPCP refusal recovery quantified, humans still pending (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Experiments isolated; production
refusal policy unchanged; no commits. Human annotations re-verified: 0/200.*

## HPCP experiment (WP6, all 200 persistent tracks, reproducible)

`scripts/phase17_hpcp_experiment.py` → `evaluations/phase17-hpcp-experiment.json`
(refusal reasons by replicating `_score_key` gates with production internals;
Serena-verified `_score_key` consumers: HPCP path + Goertzel fallback path).

- Coverage: A (production) 143/200 = 71.5%; B (unconditional Goertzel
  fallback) 170/200 = 85.0%; C (pre-registered gated fallback: tonic ≥0.10,
  mode ≥0.03, fit ≥0.55) 158/200 = 79.0%. Constants pre-registered, not fitted.
- Refusal attribution (57 HPCP refusals): tonic_margin 35, mode_margin 15,
  min_fit 7. Fallback answers 27 of the 57; both-refuse 30.
- Both-answer agreement not measurable in this run (fallback computed only on
  refusals, by design); Phase 16's independent 30-track figure stands (5/8).
- **No accuracy claim**: 0 human labels. Policy C promotes only if adjudicated
  labels later show gated-fallback answers beat refusing.

## E1 recount (WP7, descriptive)

8 swaps on production detail over 200 tracks (997069 260→130, 297608 258→128,
1342043, 4855328, 5831818, 299452, 1740984, 6227783); 0 are Drum & Bass.
Perceived-tempo evaluation still requires human perceived labels.

## Campaign activation (WP1)

Coordinator handoff package added (`annotation_campaign/HANDOFF.md`):
one-page external steps (people needed, briefs to send, setup, gate sequence
calibration×2-passes → pilot → main → adjudication → evaluation, commands).
Recruitment status: materials ready, **0 people recruited** — external blocker
named, nothing fabricated, no messages claimed sent.

## Regression status (Phase 17)

- `test_phase17.py` 5 OK (refusal attribution vs production semantics,
  Policy C constants, summarisation, committed-artifact schema A ≤ C ≤ B).
- Full Python: **554 OK (15 skipped)**. JS: **141/141 pass** (unchanged).

## Remaining (Phase 18 direction)

Human coordinator sends RECRUITMENT.md briefs → calibration qualifications →
pilot → 400 records → adjudication → score Policies A/B/C and E1 against
adjudicated perceived/store/key labels. First production candidate remains
gated fallback (Policy C shape) iff it beats refusal on adjudicated accuracy.

---

# Phase 18 addendum — full-pipeline parity achieved, production unchanged (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Contract + benchmark in
`evaluations/phase18/`. Parity ≠ accuracy (0 human labels). No commits.*

## Delivered

- **Parity contract** (`parity-contract.md`): BPM 9 stages + key 5 stages
  tagged [EXACT]/[NUMERIC]/[GAP]/[UNVALIDATED]; JS gaps named then closed below.
- **JS BPM completed (WP2):** window slicing, faithful `_aggregate_windows`
  port (valid + rescue paths, candidates/ambiguity/confidence_detail),
  `_relationship`, `_confidence_label`, and E1 port. Golden full-pipeline
  **21/21** vs Python; Python-recorded aggregation expectation reproduced.
  (Review caught one fidelity bug pre-test: pre-gate `rival_ratio` vs
  post-gate `alt_ratio` now both mirrored.)
- **JS HPCP Policy A (WP3):** hand-written radix-2 FFT, symmetric Hann,
  peak voting mirroring `_hpcp_chroma`; EDMA gates with refusal reasons.
  Golden **31/31 vs Python production**; Goertzel golden 31/31 intact;
  Policies B/C exist only as experimental options, never production-wired.
- **200-track real-audio benchmark (WP4/WP5):** identical decoded input
  (SHA-256 verified, 0 mismatches) → BPM **200/200**, key **200/200**
  (57 production refusals reproduced), mismatch catalog **empty**, window
  sections identical 200/200, confidence diffs <0.0001. Means/track:
  decode (Py) 166.3 ms; BPM Py 250.6 ms vs JS 17.8 ms; key Py 391.6 ms vs
  JS 52.8 ms (JS excludes decode by design, stated everywhere).
- **Browser-native proposal (WP6):** `browser-native-architecture.md` —
  worker model with transferable buffers, preview-only flag (default off),
  versioned contract, capability detection, rollback, promotion criteria
  requiring human-labelled evaluation on both runtimes.

## Regression status (Phase 18)

- `test_phase18.py` 3 OK; JS portable suite 10 tests OK.
- Full Python: **557 OK (15 skipped)**. JS incl. new tests: **145/145 pass**.
- Production behaviour changes: **none** (detectors/thresholds/policies intact).

## Remaining / Phase 19 direction

Browser decode path (codec/resample) is the next parity risk, unexercised
here; human campaign remains the scientific blocker (0/200). Phase 19:
staff annotators; then re-run this benchmark + human accuracy on both
runtimes before any browser-authority discussion. Grow golden hard cases
via the generator to hunt residual divergences.

---

# Phase 19 addendum — browser decode measured (diverges), Worker path works (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Artifacts in `evaluations/phase19/`.
Parity ≠ accuracy (0 human labels). No production changes; no commits.*

## Browser decode parity (WP1, Chromium vs ffmpeg, 30 tracks)

30/30 decode+render succeed (mean decode 305 ms, render 10.6 ms); sample
counts identical; PCM never identical — all 30 classified
Channel/downmix differences (RMS rel diff 8–79%, content-dependent gain).
Downstream JS window BPM on browser audio agrees with Python/ffmpeg in
only **11/30** (16/30 vs production): downmix+resampler differences flip
octave arbitrations and gated refusals. Browser decode is therefore NOT
decision-equivalent today — preview-only until equivalence is engineered
and re-measured. Corpus MP3s are 120 s previews (both decoders agree on
the file; corpus duration metadata is full-track).

## Worker + E2E (WP3/WP4)

`audio_core_worker.js`: versioned contract, sequential jobs, cooperative
cancellation (between BPM windows; HPCP pass atomic, documented), typed
error codes; lifecycle-tested in Node (6 tests). Chromium E2E harness
(off-by-default flag, verified gating): golden WAV → decode 80.1 ms →
render 2.3 ms → Worker 70.5 ms → BPM 120 result. Extension/NativeLauncher
untouched; rollback = uncheck flag.

## Extended golden (WP5)

52→64 cases (drift ✓120, change→140, competing→120, swing-hiphop→270
recorded divergence, silence-intro ✓, transient ✓, 0.5 s→None; dorian→Dm/
refuse, ambiguous→Am/refuse, weak/lowfreq→C via fallback only, modulation
fallback-refuse/production-G). Old cases byte-identical; JS == Python on
every case (pinned by existing golden suites).

## Regression status (Phase 19)

- `test_phase19.py` 4 OK; JS worker suite 6 OK; golden regeneration pin green.
- Full Python: **561 OK (15 skipped)**. JS: **151/151 pass**.
- Production behaviour changes: **none**.

## Remaining / Phase 20 direction

Decode equivalence (replicate ffmpeg downmix/resampler in JS, re-measure
with the WP1 harness; acceptance ≫11/30 downstream agreement) is the
browser blocker; human campaign (0/200) remains the scientific blocker.
No browser authority until both move.

---

# Phase 20 addendum — decode equivalence achieved, preview integrated, truncation bug fixed (2026-12-11)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Evidence in `evaluations/phase20/`.
Parity ≠ accuracy (0 human labels). No commits.*

## Root causes isolated (WP1)

- **Decoder innocent:** Chromium vs ffmpeg stereo@48k — counts identical,
  RMS ratio median 0.9999 (bytes differ at float-rounding level only).
- **Downmix mode irrelevant downstream** (mean/sum/left all 24–28/30).
- **Resampler is the flip driver:** Offline 24/30, linear 24/30,
  windowed-sinc 28/30 on the aligned 30-track subset.
- **Production truncation bug found & fixed:** `helper.command` capped
  binary stdout at 1,600,000 B while `decode_mono` requests up to
  120 s×8000×4 = 3.84 MB — short-track analysis silently heard the last
  50 s, not the opening stretch (all 200 Phase 18 segments were exactly
  400,000 samples; sample-exact match at +70 s offset). Cap now derived
  from `DECODE_SECONDS*DECODE_RATE*4`; regression-tested. Phase 19's 11/30
  conflated this span mismatch with decode differences; aligned plain
  browser path is 24/30.

## Selected approach (WP2/WP3)

Deterministic JS preprocessing: mean downmix + **swr-matched polyphase
resampler** (kernels system-identified from production ffmpeg impulse
responses, `scripts/phase20_measure_swr.py` → `ffmpeg_resample_kernel.js`;
not fitted to labels/tracks). Windowed-sinc alone measured 188/200 (94% —
below gate) and was rejected; swr-match measured **30/30 subset window
agreement, 198/200 BPM (99%) + 200/200 key** on the full corpus through
different decoders. WASM FFmpeg evaluated-not-adopted (size/init/licensing);
WebCodecs blocked (no browser MP3 demuxer). Remaining 2 BPM mismatches
classified (1 BPM rounding boundary both-E1, 1 octave arbitration).

## Integration (WP5/WP6, gates met)

- Worker contract v3: raw channels+rate in, worker preprocesses
  (swr-match @48k, sinc otherwise); v1/v2 still accepted. Lifecycle tests green.
- Extension popup preview: off-by-default flag, labelled experimental,
  core files in `app/extension/audio/`, Chromium-verified end-to-end
  (120 BPM on golden WAV). NativeLauncher/Python path untouched;
  rollback = uncheck flag. `check_extension.py` clean, popup tests pass.

## Regression status (Phase 20)

- `test_phase20.py` 4 OK (cap regression incl. full-stretch delivery,
  benchmark gates ≥190 BPM/≥195 key from committed artifact).
- Full Python: **565 OK (15 skipped)**. JS: **159/159 pass**.
- Mid-phase failure (generated kernel CRLF vs LF-only payload gate)
  diagnosed, fixed in generator, re-verified — recorded in report.
- Production detector policies/thresholds unchanged; the only production
  code change is the truncation-cap fix restoring documented decode span
  (release-note worthy; golden/audit fixtures unaffected).

## Remaining / Phase 21 direction

Cross-browser decode spot-checks (only Chromium measured), non-48k source
rates fall back to sinc, human campaign still 0/200 (scientific blocker).
Phase 21: staff annotators; then score swr-match browser path vs Python vs
humans before any authority discussion. Preview stays off by default.

---

# Phase 21 addendum — cross-browser measured, span migration quantified (2026-12-12)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Artifacts in `evaluations/phase21/`.
No detector/policy changes; no commits. Human labels still 0/200.*

## Cross-browser (WP1, 30-track harness, three comparisons kept separate)

- Chromium: decode 30/30; downstream window-BPM agree 24/30 vs Python.
- Firefox 162: decode 30/30; agreement **28/30** (closer to ffmpeg decisions
  on this subset — measured, not explained beyond decode/response diffs).
- WebKit (Playwright build): **unavailable** — no `OfflineAudioContext`
  (probe-verified); actual Safari untested, no Safari claim made.
- Key cross-browser decisions were out of this harness's scope — stated.

## Decode-span migration (WP2, 200 tracks, span-only simulation)

Old tail-span vs corrected opening span, detector code identical:
BPM changed **49/200**, key changed **93/200**, E1 flips **19**;
BPM refusals gained 4 / lost 0; key refusals gained 32 / lost 28.
All 200 tracks span-affected. No unexpected regressions (every delta
traces to span). Whether opening-span analysis is more *accurate* is
exactly what pending human labels must answer — not claimed here.

## Release & preview safety (WP3), campaign readiness (WP4)

- CHANGELOG Unreleased documents the truncation fix, expected tag churn
  (49/93/19), no-threshold-change statement, and pending validation;
  preview entry added. Version headings untouched.
- Preview verified: default off (pinned by test), labelled experimental,
  cannot write tags (text-only result path), uncheck restores disabled
  state, worker errors surface honestly. Native workflows intact.
- Campaign: readiness/checklist/status-template docs added; materials
  verified executable by a coordinator alone. Recruitment itself still
  requires a human to send briefs — 0 recruited, 0 records, accurately reported.

## Regression status (Phase 21)

- `test_phase21.py` 4 OK (span counts pin, cross-browser matrix pin incl.
  WebKit blocker, extension-copy drift byte-equality, preview default-off pin).
- Full Python: **569 OK (15 skipped)**. JS: **159/159 pass**.
- Golden 64 cases untouched (no new fixtures warranted this phase:
  cross-browser findings are engine measurements, span effects already
  covered by the migration report).

## Remaining / Phase 22 direction

(1) Human coordinator sends briefs (standing blocker); (2) Safari/Firefox
hardware spot-checks reusing the WP1 harness; (3) with labels, score
span-fix impact and browser-path accuracy before any distribution step.
Readiness stays split: internal dev ready, preview ready as-is,
broader distribution NOT yet, human evaluation blocked.

---

# Phase 22 addendum — activation package + dry run proven, recruitment still external (2026-12-12)

*Full report: `docs/history/DEVELOPMENT-HISTORY.md`. Artifacts in `evaluations/phase22/`.
No production policy changes; no commits. Human labels still 0/200.*

## Delivered

- **Coordinator package** (`coordinator-package.md`): purpose/commitment,
  A/B/adjudicator roles, calibration + pilot gates, main campaign, privacy,
  delivery/integrity, exact commands, escalation — executable without repo
  knowledge. **Recruitment messages** copy-ready (A, B, adjudicator);
  **status**: Prepared ✅ / Sent 0 / Responses 0 / Interested 0 /
  Confirmed 0 / Active 0 / Qualified 0 — nothing sent, nobody claimed.
- **Workflow dry run (WP2, synthetic, %TEMP%-isolated):** A PASS×2 qualified;
  B FAIL→PASS→PASS qualified (retest preserved, attempts never merged);
  pilot records validate + ingest with dedupe; agreement `ok`;
  adjudication resolved+unresolved preserved; synthetic evaluation computes.
  **Contamination guard verified:** real progress file byte-identical,
  repo inbox still absent — synthetic data cannot masquerade as progress.
- **Browser availability (WP3):** Chromium ✅, Firefox ✅ (decode harness),
  Playwright WebKit ⚠️ blocked (no OfflineAudioContext, probe-verified —
  engine proxy only), Safari ❌ untested (no macOS host; instructions ready).
- **Span-accuracy preparation (WP4):** paired dataset
  (`span-paired-results.json`: hashes, span defs, historical/corrected arms,
  human arm null-pending) + pre-registered scoring plan (perceived/store
  separate, refusals as coverage, paired span comparison). No accuracy yet.
- **Release gate (WP5):** five separate verdicts — internal dev ✅,
  internal preview ✅ (off-by-default, labelled, rollback-tested),
  controlled external testing ⚠️ conditional, broader distribution ❌,
  human evaluation ❌ blocked. Preview safety checklist all verified.
- **Resources (WP6):** Chromium heap 3.7→80.7 MB across a 120 s decode+
  analyse probe (upper bound; preview transfers buffers out); lifecycle/
  cancellation tested; background-tab and >10 min files unmeasured — recorded.

## Regression status (Phase 22)

- `test_phase22.py` 4 OK (dry-run artifact + contamination guard, real
  progress still zero, paired-dataset shape, WebKit honesty pin).
- Full Python: **573 OK (15 skipped)**. JS: **159/159 pass**.

## Remaining / Phase 23 direction

Human coordinator sends briefs (standing blocker) → calibration → pilot →
400 records → adjudication → span/policy accuracy scoring. Safari/Firefox
hardware spot-checks per `browser-test-instructions.md`. No distribution
step until human-labelled evidence exists.
