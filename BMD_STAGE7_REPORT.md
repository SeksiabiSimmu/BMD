# BMD Stage 7 Report — Real-World Corpus & Annotation Infrastructure

*No production changes, no commits/tags/pushes. Audio kept outside Git in
`%TEMP%\bmd-stage7-corpus\` (780 files, SHA-256 in the manifest).*

## 1. Baseline verification

HEAD `9416491`, production untouched (verified empty diff). Stage 2/5/6
artifacts intact; spent holdout (284) not accessed this stage (locked again
by the new harness marker for its own confirmation partition).

## 2. Corpus provenance

**Beatport EDM Key Dataset** (Zenodo 1101082, CC-BY-SA-4.0 as declared):
1487 key-labelled tracks with store metadata for 792; the corpus freezes the
**780 tracks present in both** `keys.zip` and `original_metadata.zip` **with
audio present** in `audio.zip`, after dedup (below). Human tempo annotations
(Schreiber & Müller, ISMIR 2018, Zenodo 3553625, CC-BY-4.0) cover a disjoint
GiantSteps-Tempo id set whose audio is not in this archive — recorded as a
provenance gap, not substituted.

## 3. Independence verification (`stage7-overlap-audit.json`)

- Beatport ids: **0 overlap** with the 600 GiantSteps+ ids.
- Audio SHA-256: **0 collisions** with the GiantSteps+ audio hashes (600 computed).
- Tier-S synthetic corpus: disjoint by construction (different generator/seeds).
- Result: 780 corpus tracks, 0 exclusions needed.

Labels are preserved in both source tiers per track — `keys_txt` (analyst
annotations shipped with the dataset) and `store_meta` (Beatport store field).
They agree verbatim on only **8/780** tracks; disagreement is data, kept, and
evaluated separately everywhere below. Neither tier is human-verified in the
fresh-annotation sense; the annotation tool (below) is the upgrade path.

## 4. Annotation methodology & tooling

- Schema: `evaluations/stage7-annotation-schema.json` (BPM primary/alternative/
  stability/confidence; key tonic/mode incl. modal family, alternatives,
  stability/confidence; ambiguity flags; prior-labels-seen honesty field).
- Tool: `tests/stage7_annotate.html` — single-file local page (manifest load,
  audio player, full form, localStorage, JSON+CSV export). Detector predictions
  are never shown; prior commercial labels sit collapsed behind a peek toggle
  whose use is recorded. **Verified end-to-end with Playwright** (load 368-track
  manifest, annotate, export schema-shaped record).
- Human annotations collected this stage: **0** (no annotators were available;
  inter-annotator agreement therefore not yet computable — stated plainly
  rather than simulated). The infrastructure is ready for a human pass that
  upgrades tracks to the human tier without touching commercial tiers.

## 5. Partitions (frozen)

Stratified by (primary genre × key mode family), seed 20261209, shuffled deal:
**dev 309 / validation 230 / confirmation 241**, disjoint by construction
(`stage7-partition-manifest.json`, manifest SHA recorded). Confirmation is
locked in `tests/stage7_benchmark.py` (flag + once-only marker) and was **not**
evaluated this stage.

## 6. Baseline reproduction (dev partition, 309 tracks)

Key vs `keys_txt` (analyst labels): SHIP **25.2% exact / 33.8% precision / 74.8%
coverage**; KK fallback 14.6% / 31.3% / 46.6%; POOL_MEAN 25.6% (+1 track);
POOL_MED 24.6%. Vs `store_meta`: SHIP 20.4% / 27.3%. BPM vs store tempo:
primary 62.8%, primary-or-alternative 79.3%.

Reading: HPCP's superiority over KK reproduces on fresh real data (+10.6 pts
exact), but absolute numbers sit well below the GiantSteps+ holdout (43.3%).
The likeliest explanations are label-tier noise (the two label sources disagree
99% of the time, capping measurable exactness under either) and corpus
composition (Hip-Hop/Minimal/Breaks cells absent from GiantSteps+). These dev
numbers are therefore **lower bounds under noisy GT**, not a detector regression
signal. Pooling is flat again (+1 track) — third corpus, same null.

## 7. Genre coverage vs targets

| Target cell | Corpus count | Met |
|---|---|---|
| Drum & Bass | 41 | ✓ |
| House family | ≥200 across subgenres | ✓ |
| Techno | 51 | ✓ |
| EDM umbrella | majority of corpus | ✓ |
| Modal ≥40 | 11 flavour labels | **✗ documented gap** |

## 8. Benchmark infrastructure

`tests/stage7_benchmark.py` extends the Stage-5/6 harness pattern to the new
manifest format: one production decode per track, SHIP/KK/POOL variants, BPM
structured result, per-tier key evaluation (never merged), partition lockout.
Deterministic; raw rows to `%TEMP%\bmd-stage7-out\`.

## 9. Limitations

1. Key GT is analyst/commercial tier, not fresh double-blind human annotation;
   the two label tiers mutually disagree at 99% — measured accuracy is bounded
   by label noise whichever tier is treated as truth.
2. Tempo GT is commercial (Beatport store BPM); human tempo annotations exist
   only for disjoint ids whose audio we do not hold.
3. Modal cell unmet (11 tracks) — modal evaluation remains Tier-S only.
4. Excerpts are Beatport previews (short-form); long-form behaviour still
   evidenced only by GiantSteps+ 2-minute excerpts.
5. No human annotations were collected; IAA is not yet computable.

## 10. Stage 8 recommendation

1. **Human annotation pass** with the shipped tool on the dev partition first
   (double-annotate a 60-track reliability subset; adjudicate disagreements;
   publish IAA) — this upgrades the corpus from commercial to human-verified tiers.
2. Freeze final config; single confirmation evaluation on the locked 241.
3. POOL_MEAN adoption only if it wins on *human* labels with paired CI excluding 0.
4. Modal cell acquisition (commissioned annotations on modal repertoire) before
   any modal-rule work resumes.
