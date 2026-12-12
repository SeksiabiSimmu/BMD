# Stage 8 Annotation Guidelines

**Guideline version: `bmd-annotation-guidelines-v2`** (Stage 10; the tool stamps this
version into every record it saves. Records without the field are pre-Stage-10 and
remain valid.)
**Execution plan: `evaluations/STAGE10_ANNOTATION_PLAN.md`** (roles, launch steps,
calibration gate, backup/ingest commands).

*For listeners annotating Stage 7 corpus tracks. You need no music-theory training.
You will not see any existing labels or detector predictions — judge only what you hear.
If you cannot tell, say so: an honest "cannot determine" is a correct annotation,
a guessed label is a corrupted record.*

## 1. Finding the beat (BPM)

1. Play the track and tap along (or nod) to the main pulse — the beat you would
   clap to. Count beats for 15–30 seconds and compute BPM = beats × (60/seconds).
2. Electronic tracks usually have a rock-steady tempo. If the pulse drifts, mark
   stability = `changing` and give the tempo of the main section.
3. **Half-time vs double-time:** the same music can be felt at half or double speed.
   Ask: where does the kick/snare pattern *breathe*? If snare hits land on beats
   2 and 4 of a 4-beat bar, that bar's tempo is the primary. If you mainly feel
   every *other* pulse (e.g. a slow heartbeat under fast hats), the slower tempo
   is primary and the faster belongs in "alternative". Record both when both feel
   defensible — never force one. Name the relationship (half-time/double-time).

## 2. Finding the tonic (key centre)

1. Hum or tap along with the bass/lowest melodic line. The tonic is the note the
   music feels like "home" — the one it keeps returning to, especially at phrase
   starts/ends and at the very end of the excerpt.
2. Check candidate tonics against the bass at structural points (first bar,
   breakdown entry, final bar). The tonic should be a *pitch class* (e.g. "F#"),
   regardless of octave.

## 3. Major or minor?

1. Play the tonic in your head against the track's main chords.
2. Major feels bright/open; minor feels darker. A useful check: the third above
   the tonic — major thirds sound "happy", minor thirds "sad".
3. Beware the **relative pair**: C major and A minor share every pitch. They are
   distinguished *only* by which centre the music emphasizes (bass, starts/ends).
   If you genuinely cannot tell which centre, record the one you hear more and put
   the other in "alternatives", confidence ≤3.

## 4. Modal families (only when major/minor clearly does not fit)

Modes are scales with a different "home" note pattern. You only need the common
ones, and only when the track resists major/minor:

- **Dorian** — minor-like, but the note a whole step above the tonic sounds bright
  (raised 6th). Common in folk/EDM loops. Feels like minor with a lift in it.
- **Phrygian** — dark, tense; the half-step above the tonic dominates.
- **Lydian** — major-like but floating/dreamy (raised 4th).
- **Mixolydian** — major-like but bluesy/rocky (flattened 7th).
Use these labels only when confident; otherwise `ambiguous` with the tonic you hear.

## 5. Ambiguity, modulation, and "cannot determine"

- **Genuinely ambiguous:** two centres alternate evenly (e.g. loops bouncing
  between relative major/minor). Record the stronger one, list the other as
  alternative, flag `genuinely_ambiguous`, confidence ≤3.
- **Modulating:** the home note clearly changes part-way. Mark `modulating`,
  give the *first* key as primary, note the second in alternatives/notes.
- **Cannot determine:** sparse/noisy/atonal material or an excerpt too short to
  judge. This is a complete, valid annotation — never guess to fill the box.
- **Insufficient audio:** if the file is silent/corrupt/unplayable, status =
  `unusable_audio` and stop.

## 6. Confidence (1–5), used consistently

- **5** — certain; could defend by singing the tonic/beat back.
- **4** — confident; minor doubt only.
- **3** — leaning one way; a real alternative exists.
- **2** — weak lean; mostly guessing between two.
- **1** — no idea (prefer `cannot determine` over a 1–2 guess).

## 7. Calibration exercise (before the main sample)

Play the 12 calibration tracks listed in the sampling manifest (synthetic files
whose answers are known by construction — they were *built* to be, e.g., a track
built on a C-major progression at exactly 128 BPM, an A-minor loop, a D-dorian
loop, a swung hip-hop pattern at 72 BPM felt half-time at 144 subdivisions).
Annotate them blind, then compare with the manifest's `known_answers`. If your
beat/key answers diverge systematically (e.g. you consistently hear double-time),
re-read §1/§3 and redo the exercise before touching the real sample. Calibration
disagreements about definitions should be raised before the main pass, not after.

---

## 8. Stage 7 protocol refinement — what your BPM number means (read before annotating)

Your **Primary BPM is the tempo you perceive** — the pulse you would clap to
(§1). It is *not* a catalog/store tempo: you will never be shown store BPM,
analyst labels, or detector predictions, and you must not look them up. The
evaluation keeps three targets conceptually separate, and annotators record
only the first:

1. **Perceived beat tempo (you record this).** The main pulse as felt, with the
   alternative recorded when a half/double reading is also defensible (§1.3).
2. **Written/catalog tempo** (never shown to you; compared only afterwards,
   during analysis). Catalog values can differ from perception by an octave —
   that gap is itself a research finding, not an annotator error.
3. **Beat-grid interpretation.** The tool does not capture beat phase/downbeat
   position. If phase matters to your answers (e.g. you felt the pulse clearly
   but the bar lines seemed offset), note it in Notes with the approximate
   offset in beats. Do not let phase uncertainty change your tempo value —
   report the tempo and flag the ambiguity.

Practical rules added by this refinement:

- **Time range.** Judge the whole excerpt you are given, but base the primary
  tempo on the *main body* of the track, not a breakdown/intro unless that is
  most of the excerpt. If tempo genuinely changes, mark stability = `changing`,
  record the main-section tempo as primary, and describe the change (where,
  from what to what) in Notes.
- **No reliable single tempo** is a valid outcome: if the music is rubato,
  pulse-free, or equally supports two unrelated tempos, set Primary BPM to
  your best lean *only if you have one*, mark `genuinely_ambiguous`, list the
  rival in Alternative BPM with relationship `other`, confidence ≤2. If you
  have no lean at all, leave Primary BPM empty, stability `no_pulse`/`unknown`,
  and say so in Notes. An honest empty beats an invented number.

## 9. Stage 7 protocol refinement — key targets

You record one tonic (+mode) judgment; analysis separates the targets:

- **Tonic (pitch class)** — your "home note" (§2). This is scored independently also
  when mode is uncertain: give your best tonic even if mode is `ambiguous`.
- **Mode** — major/minor/modal only when you can hear it (§3–§4). Mode accuracy
  is later scored *conditional on correct tonic*, so do not distort your tonic
  to fit a mode you cannot hear.
- **Exact key** is tonic+mode together — you do not need to force it. Prefer:
  tonic best-guess + mode `ambiguous`/`cannot_determine` over a guessed mode.
- **Tonal class.** If the material is not reliably tonal at all, choose mode
  `atonal` (no stable centre) or `cannot_determine` (cannot judge from the
  excerpt) and explain in Notes — both are complete annotations (§5). A modal
  flavour you can name (dorian/phrygian/lydian/mixolydian, §4) is preferred
  over forcing major/minor.
- **Modulation/time range.** If the centre changes, mark `modulating`, primary =
  first key, and put the later key + approximate position in Notes (§5).
  Judge tonic primarily from structural points (starts/ends, §2) across the
  whole excerpt.

## 10. Multi-annotator workflow (Stage 7)

- Each track is annotated **independently by at least two annotators** where
  practical. You never see other annotators' answers before submitting your own
  (the tool enforces blindness; pooled imports go to a read-only adjudication
  pool, never into your own record store).
- **Prior-knowledge honesty is part of the data:** tick "I recognised this
  track" whenever true (§Prior knowledge in the tool), even if you then
  annotate blind-honestly. Recognised tracks are flagged in analysis, not
  discarded silently.
- **Disagreements are data.** Where you and another annotator differ, neither
  record is edited afterwards. A separate adjudicator resolves conflicts with
  originals preserved (tool's adjudication panel); unresolved conflicts stay
  unresolved and are reported as such.
- **Low confidence is not a defect.** Confidence 1–3 with an honest alternative
  is more valuable than a forced 4–5. Agreement statistics treat low-confidence
  labels accordingly; never inflate confidence to look consistent.
- **Pilot status (honest):** the workflow above was tooling-verified with a
  synthetic calibration fixture (blind load → save → reveal-after-submit) —
  that dry run contains **zero** human annotations and proves only that the
  machinery works. Real collection starts only when real annotators sit down
  with the 200-track sampling manifest (104 dev + 96 validation).

## 11. Schema note (Stage 7, amended Stage 9)

Stage 9 added one optional field, `bpm.store_convention_bpm` (§12); all v1
records remain valid without it. Otherwise no schema change: the v1 record
(perceived primary/alternative BPM + relationship, stability, tempo_changes,
confidence, ambiguity flag; tonic, mode, alternative, genuinely_ambiguous,
modulating, tonal stability, confidence, prior_knowledge,
listening_completed, status) already captures §8–§10. Beat-grid phase and
exact time ranges live in Notes/flags by design (free text, analysed
qualitatively) — do not invent numeric fields ad hoc.

## 12. Perceived tempo vs store-convention BPM (Stage 9)

These are two different questions, scored separately — never merge them:

- **Primary BPM (perceived musical tempo):** the tempo you actually feel in
  the music (§1). This is the default judgment. When half/double-time both
  feel defensible, the felt one is primary, the other goes in Alternative.
- **Store-convention BPM (optional):** only fill this if you can separately
  judge how a store such as Beatport would catalogue this track — i.e. the
  genre's labelling convention, which sometimes sits at double/half the felt
  tempo (notably breakbeat / drum & bass and halftime-feel material). If you
  cannot make that judgment independently, leave it blank: blank is honest
  missing data, and analysis treats it as missing — it is never copied from
  your Primary BPM.

The Stage 8 E1 gains were measured against store BPM only. Whether they help
or hurt *perceived* tempo is exactly what this human pass must establish, so
please do not reverse-engineer one field from the other.
