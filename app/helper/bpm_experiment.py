"""Isolated Stage-6 E1 candidate (Detection Stage 6 derivation): frozen reference.

Stage 8 update: after confirmation-241 also showed 24 gained / 0 lost
(CI [15, 33]; BPM_KEY_AUDIT.md Stage 8 addendum), the E1 rule was integrated
into production as audio_core._apply_e1_swap (applied in bpm_from_segments and
detect_bpm_detailed). This module remains the standalone frozen reference
implementation and its tests (tests/test_bpm_e1_candidate.py) pin the rule;
it is still excluded from the installer payload (RESEARCH_ONLY in
scripts/build_release.py, like key_experiment.py). It transforms an
already-produced detect_bpm_detailed() dict, in a copy.

Frozen E1 rule (do not alter without re-deriving it): apply iff
ambiguity == 'half-time', alt_bpm and primary bpm are both present (and valid),
and _tempo_prior(alt_bpm) / _tempo_prior(primary_bpm) >= E1_PRIOR_RATIO_MIN,
where the prior is exp(-0.5 * (log2(bpm / 110.0) / 0.8) ** 2) as in
audio_core._tempo_prior (audio_core.py:339-342). The threshold sits in the
derivation gap (max primary-correct sibling ratio 1.3094 < 1.4 < next caught
1.4468; validation 27 gained / 0 lost). E4 (section-disagreement handling) is
deliberately NOT part of this candidate.

The prior formula is replicated here rather than imported from audio_core so
this candidate is standalone stdlib-only and the frozen rule cannot silently
drift if production changes its prior. tempo_prior() returns None for invalid
input instead of raising; e1_applies() never raises on malformed detail.
"""
import math

# Sits in the Stage-6 derivation gap: max primary-correct sibling ratio 1.3094
# (the 175/88 DnB sentinel) < 1.4 < next caught ratio 1.4468.
E1_PRIOR_RATIO_MIN = 1.4


def _valid_bpm(value):
    """A usable BPM number: a finite int/float (not bool, not str) greater than 0."""
    if not (isinstance(value, (int, float)) and not isinstance(value, bool)):
        return False
    try:
        return math.isfinite(value) and value > 0
    except OverflowError:      # huge int (e.g. 10**400) overflows float conversion in isfinite
        return False


def tempo_prior(bpm):
    """Production _tempo_prior (audio_core.py:339-342), replicated; None if invalid.

    Never raises: subnormal positives pass _valid_bpm but bpm/110.0 can underflow
    to 0.0 (log2 would raise ValueError) and the exp itself can underflow to 0.0
    (e.g. 1e-320) — both are treated as no usable prior, i.e. None.
    """
    if not _valid_bpm(bpm):
        return None
    try:
        ratio = bpm / 110.0
        if ratio <= 0:
            return None
        prior = math.exp(-0.5 * (math.log2(ratio) / 0.8) ** 2)
    except (ValueError, OverflowError):
        return None
    return prior if prior > 0 else None


def e1_applies(detail):
    """Frozen E1 predicate on a detect_bpm_detailed() dict. Never raises.

    True iff ambiguity is exactly 'half-time', bpm and alt_bpm are present and
    valid numbers, and tempo_prior(alt_bpm) / tempo_prior(bpm) >= 1.4.
    Missing/None/non-string ambiguity, missing/None/invalid BPMs (including
    non-numeric, <= 0, NaN, inf), and non-dict detail all yield False.
    """
    if not isinstance(detail, dict):
        return False
    if detail.get('ambiguity') != 'half-time':
        return False
    primary = detail.get('bpm')
    alt = detail.get('alt_bpm')
    if not _valid_bpm(primary) or not _valid_bpm(alt):
        return False
    prior_primary = tempo_prior(primary)
    prior_alt = tempo_prior(alt)
    if not prior_primary or not prior_alt:      # None (invalid) or underflowed to 0.0
        return False
    try:
        return prior_alt / prior_primary >= E1_PRIOR_RATIO_MIN
    except (OverflowError, ZeroDivisionError, ValueError):
        return False


def apply_e1(detail):
    """Return a new dict with the E1 swap applied, or a copy if it does not apply.

    Input is never mutated; the copy is shallow (nested values such as
    `candidates` and `confidence_detail` are shared with the input, their
    content untouched). If E1 applies: bpm/alt_bpm are swapped (both
    candidates preserved), ambiguity/confidence_detail/candidates/contested/
    rescued are preserved unchanged, e1_applied is True and
    e1_original_bpm is the old primary bpm. Otherwise the copy carries
    e1_applied False and e1_original_bpm None. A refusal-shaped detail
    (bpm None) therefore passes through unchanged apart from those two keys.

    Idempotent: a detail already marked e1_applied=True is copied as-is
    (e1_original_bpm defaulted to None if absent, existing value preserved),
    so apply_e1(apply_e1(d)) == apply_e1(d) and never re-swaps. None in, None out.
    """
    if detail is None:
        return None
    if not isinstance(detail, dict):
        return dict(detail) if hasattr(detail, 'keys') else detail
    result = dict(detail)
    if detail.get('e1_applied') is True:
        result.setdefault('e1_original_bpm', None)
        return result
    if e1_applies(detail):
        result['bpm'] = detail.get('alt_bpm')
        result['alt_bpm'] = detail.get('bpm')
        result['e1_applied'] = True
        result['e1_original_bpm'] = detail.get('bpm')
    else:
        result['e1_applied'] = False
        result['e1_original_bpm'] = None
    return result
