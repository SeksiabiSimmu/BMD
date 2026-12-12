# Stage 7 Dataset Methodology

## Sources investigated

| Source | Legal basis | Annotations | Verdict |
|---|---|---|---|
| Beatport EDM Key Dataset (Zenodo 1101082) | CC-BY-SA-4.0 (Zenodo-declared) | Key labels per track (`keys/*.txt`, analyst pitch-class annotations from the Faraldo thesis corpus) + full Beatport store metadata (genre, BPM, key field, duration, artists) | **Adopted as Tier-R (commercial/analyst labels — see provenance tiers below)** |
| GiantSteps Tempo crowdsourced annotations (Schreiber & Müller, ISMIR 2018; Zenodo 3553625) | CC-BY-4.0 | Human tempo annotations (primary + distribution) for the GiantSteps-Tempo track set | Adopted as provenance reference; its track ids do not intersect the key corpus (0 overlap), so it supplies no labels for our tracks — documented gap |
| GTZAN (HF mirror `storylinez/gtzan-music-genre-dataset`) | Re-upload; original GTZAN terms are research-use | Genre only — **no key/BPM ground truth** in the release | Rejected for key/BPM confirmation |
| GiantSteps (non-plus) | Same Beatport population as GiantSteps+ | Beatport-derived labels | Rejected: shared provenance + probable id overlap with the consumed 600 |
| FMA / MTG-Jamendo | CC per-track (FMA) / API-gated (Jamendo) | Genre/tags; no key/BPM ground truth | Rejected: no usable GT; download gated/heavyweight |

## Corpus (Tier-R)

- **Population:** Beatport EDM Key Dataset tracks present in both `keys.zip` and
  `original_metadata.zip` (780 tracks), further restricted to tracks whose audio
  is present in `audio.zip` at freeze time.
- **Independence (verified):** Beatport track ids in this source have **zero**
  overlap with the 600 GiantSteps+ ids (checked by exact id set difference);
  audio SHA-256 dedup against the GiantSteps+ audio (already local) is run as a
  second layer at freeze (see `stage7-overlap-audit.json`). Different filenames
  are never assumed to mean different recordings.
- **Key labels (two preserved sources, never silently merged):**
  `keys_txt` — analyst pitch-class annotations shipped with the dataset
  (primary label for evaluation); `store_meta` — Beatport store `key` field.
  They disagree on 772/780 tracks (only 8 agree verbatim): both are recorded per
  track in the manifest, disagreement is preserved as data. Evaluation against
  `keys_txt` is the headline; against `store_meta` is reported alongside, never
  averaged into one number.
- **BPM labels:** Beatport store `bpm` field (commercial tier). No human tempo
  annotations exist for these ids (Schreiber's set covers disjoint ids), so BPM
  results on this corpus are labelled commercial-GT, distinct from human-verified.
- **Modal:** Beatport labels are major/minor (plus 35 `X`/unknown and ~11 modal
  flavour labels). The ≥40 modal target is **not met** by this source; modal
  evaluation remains Tier-S synthetic only until human annotation (below) adds
  modal labels. This gap is recorded, not papered over.
- **Genre cells (primary store genre):** DnB 41, House-family ≥200 across
  subgenres, Techno 51, Electro House 53, Progressive House 50, Trance 46,
  Hip-Hop/R&B 51, Breaks 49, Electronica 99 — minimum cell targets met for
  DnB/House/Techno/EDM umbrellas (see manifest counts).

## Partitioning (frozen at corpus freeze)

Stratified by (primary genre × key mode family), seed 20261209, alternating
assignment shuffled within strata (mirrors the Stage-2 split construction):
**dev 40% / validation 30% / confirmation 30%**, track-level disjoint (one
recording = one id here; hash dedup precedes partitioning). Regenerating the
partition from the manifest is deterministic (IDs sorted within strata by the
seeded shuffle — algorithm and seed recorded in `stage7-partition-manifest.json`).
The confirmation partition is locked: evaluation requires the harness
`--confirm-holdout` flag and runs once.

## Annotation upgrade path (human labels)

`tests/stage7_annotate.html` (local, no server dependency beyond static serving)
implements the schema in `evaluations/stage7-annotation-schema.json`: listen →
record BPM (primary/alternative/stability/confidence), tonic, mode (incl.
dorian/phrygian/lydian/mixolydian/aeolian/locrian/ambiguous/atonal), alternative
interpretations, stability, confidence, ambiguity flags, notes. Detector
predictions are never shown; prior commercial labels sit collapsed behind an
explicit peek toggle whose use is recorded (`prior_labels_seen`). Exports JSON
(schema-valid records) and CSV. Verified end-to-end with Playwright (manifest
load, annotate, save, export). Human re-annotation upgrades a track's labels to
the human tier (`key_labels.human`, `bpm_labels.human_primary`) without touching
the commercial tiers — disagreements remain preserved for adjudication studies.

## Limitations

1. Key GT is analyst/commercial, not fresh double-blind human annotation;
   inter-annotator agreement cannot be computed for it (single label source).
2. Tempo GT is commercial (Beatport) for this corpus; human tempo GT exists
   only for disjoint ids (Schreiber) whose audio we do not hold.
3. Modal coverage is effectively absent (11 flavour labels, mostly `X`).
4. Beatport previews are 30–60 s excerpts in some cases — long-form behaviour
   (intros/modulation over full tracks) remains under-tested by any corpus here.
5. Audio is retained outside Git (Zenodo CC-BY-SA research distribution);
   the manifest records hashes so any holder can verify the identical files.
