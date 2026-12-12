"""Stage-6 E1 candidate units (app/helper/bpm_experiment.py): the frozen rule
(half-time + alt prior ratio >= 1.4 swaps primary/alt) and nothing else. Synthetic
detail dicts shaped like audio_core.detect_bpm_detailed / _empty_detail output;
production detection is only read, never invoked or modified here.
"""
import copy
import math
import unittest

from support import tmpdir  # noqa: F401  (importing support puts app/helper on sys.path)

from bpm_experiment import E1_PRIOR_RATIO_MIN, apply_e1, e1_applies, tempo_prior


def _deep_same(a, b):
    """Equality where NaN equals NaN (invalid-BPM fixtures carry NaN by design)."""
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_deep_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_deep_same(x, y) for x, y in zip(a, b))
    return a == b


def _finite_number(value):
    """math.isfinite without the huge-int OverflowError (mirrors the D1 guard)."""
    if not (isinstance(value, (int, float)) and not isinstance(value, bool)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _relationship(primary, alt):
    """Test-side mirror of audio_core._relationship for building candidate stubs."""
    if not (_finite_number(primary) and _finite_number(alt) and primary > 0):
        return 'subdivision'
    ratio = alt / primary
    for target, label in ((2.0, 'double-time'), (0.5, 'half-time'),
                          (1.5, 'triplet-related'), (2.0 / 3.0, 'triplet-related')):
        if abs(ratio - target) <= 0.02 * target:
            return label
    return 'subdivision'


def make_detail(primary=200, alt=100, ambiguity='half-time', **overrides):
    """A detect_bpm_detailed-shaped dict (keys as in _empty_detail/_aggregate_windows)."""
    if primary is None:
        candidates = []
    else:
        candidates = [{'bpm': primary, 'relationship': 'primary', 'score': 1.0}]
        if alt is not None:
            candidates.append({'bpm': alt, 'relationship': _relationship(primary, alt),
                               'score': 0.8})
    detail = {'bpm': primary, 'confidence': 0.9, 'alt_bpm': alt, 'contested': alt is not None,
              'rescued': False, 'sections': [primary, primary], 'section_times': [15.0, 45.0],
              'candidates': candidates, 'ambiguity': ambiguity,
              'confidence_detail': {'signal_quality': 1.0, 'evidence_strength': 0.7,
                                    'candidate_separation': 0.2, 'section_agreement': 1.0},
              'confidence_label': 'high', 'coverage': 1.0}
    detail.update(overrides)
    return detail


def _ratio(primary, alt):
    return tempo_prior(alt) / tempo_prior(primary)


def _alt_for_ratio(primary, target):
    """Solve tempo_prior(alt)/tempo_prior(primary) == target for alt on the same
    side of 110 as primary, independently of the module: with x=log2(primary/110)
    and y=log2(alt/110), ln(target) = (x^2 - y^2) / (2 * 0.8^2)."""
    x = math.log2(primary / 110.0)
    y = math.sqrt(x * x - 2 * 0.8 ** 2 * math.log(target))
    return 110.0 * 2 ** y


def _alt_at_boundary(primary, *, below):
    """Alt whose module ratio is within 1e-6 of 1.4 on the requested side:
    nudges the analytic solution toward/away from 110 in 1e-12 steps (moving
    toward 110 raises the alt prior) until the module's own ratio crosses."""
    alt = _alt_for_ratio(primary, E1_PRIOR_RATIO_MIN)
    for _ in range(100000):
        ratio = _ratio(primary, alt)
        if below and ratio < E1_PRIOR_RATIO_MIN:
            break
        if not below and ratio >= E1_PRIOR_RATIO_MIN:
            break
        alt *= (1 + 1e-12) if below else (1 - 1e-12)
    return alt


class TempoPriorTests(unittest.TestCase):
    def test_prior_at_110_is_one(self):
        self.assertEqual(tempo_prior(110), 1.0)
        self.assertEqual(tempo_prior(110.0), 1.0)

    def test_prior_matches_production_formula(self):
        for bpm in (50, 70, 88, 100, 110, 140, 175, 200, 300):
            expected = math.exp(-0.5 * (math.log2(bpm / 110.0) / 0.8) ** 2)
            self.assertAlmostEqual(tempo_prior(bpm), expected, places=12, msg=str(bpm))

    def test_prior_invalid_input_returns_none_without_raising(self):
        for bad in (0, -5, float('nan'), float('inf'), '120', None, True, [120]):
            self.assertIsNone(tempo_prior(bad), repr(bad))

    def test_prior_huge_int_returns_none_without_raising(self):
        # Regression (D1): math.isfinite(10**400) raises OverflowError (int too
        # large to convert to float); the valid-BPM guard must treat it invalid.
        self.assertIsNone(tempo_prior(10 ** 400))
        self.assertIsNone(tempo_prior(-(10 ** 400)))

    def test_prior_subnormal_returns_none_without_raising(self):
        # Regression (round-2 WARNING): subnormal positives pass _valid_bpm
        # (finite, >0) but bpm/110.0 underflows (5e-324 -> 0.0, log2 raises
        # ValueError) or the prior itself underflows to 0.0 (1e-320); both
        # must yield None, never raise and never a bogus 0.0 prior.
        self.assertIsNone(tempo_prior(5e-324))
        self.assertIsNone(tempo_prior(1e-320))

    def test_threshold_constant_is_frozen_at_1_4(self):
        self.assertEqual(E1_PRIOR_RATIO_MIN, 1.4)


class E1AppliesTests(unittest.TestCase):
    def assert_not_applied(self, detail):
        """Predicate False, and apply_e1 returns an unchanged copy (flagged False)."""
        self.assertFalse(e1_applies(detail), repr(detail)[:200])
        snapshot = copy.deepcopy(detail)
        result = apply_e1(detail)
        self.assertTrue(_deep_same(detail, snapshot), 'input must not be mutated')
        self.assertIsNot(result, detail)
        self.assertIs(result['e1_applied'], False)
        self.assertIsNone(result['e1_original_bpm'])
        for key, value in snapshot.items():
            self.assertTrue(_deep_same(result[key], value), key)
        return result

    def test_half_time_with_ratio_at_least_1_4_applies(self):
        detail = make_detail(primary=200, alt=100)          # ratio ~1.76
        self.assertGreaterEqual(_ratio(200, 100), 1.4)
        self.assertTrue(e1_applies(detail))

    def test_half_time_with_ratio_below_1_4_does_not_apply(self):
        detail = make_detail(primary=140, alt=70)
        self.assertLess(_ratio(140, 70), 1.4)
        self.assert_not_applied(detail)

    def test_missing_alt_bpm_none_and_absent_key(self):
        self.assert_not_applied(make_detail(primary=200, alt=None))
        detail = make_detail(primary=200, alt=100)
        del detail['alt_bpm']
        self.assert_not_applied(detail)

    def test_missing_or_none_primary_bpm(self):
        self.assert_not_applied(make_detail(primary=None, alt=100))
        detail = make_detail(primary=200, alt=100)
        del detail['bpm']
        self.assert_not_applied(detail)

    def test_malformed_ambiguity_never_applies_or_raises(self):
        detail = make_detail(primary=200, alt=100)
        del detail['ambiguity']
        self.assert_not_applied(detail)
        for bad in (None, 42, 'banana', '', b'half-time'):
            self.assert_not_applied(make_detail(primary=200, alt=100, ambiguity=bad))

    def test_dnb_sentinel_175_over_88_stays_below_threshold(self):
        # Derivation sentinel: primary-correct 175/88 ratio is 1.3094 < 1.4, so a
        # genuine DnB reading must NOT be swapped to its half-time sibling.
        self.assertAlmostEqual(_ratio(175, 88), 1.3094, delta=1e-3)
        self.assertLess(_ratio(175, 88), E1_PRIOR_RATIO_MIN)
        self.assert_not_applied(make_detail(primary=175, alt=88))

    def test_double_time_above_threshold_does_not_apply(self):
        detail = make_detail(primary=60, alt=120, ambiguity='double-time')
        self.assertGreaterEqual(_ratio(60, 120), 1.4)       # would apply as half-time
        self.assert_not_applied(detail)

    def test_section_disagreement_does_not_apply_e4_not_implemented(self):
        # A would-be E4 shape (section-disagreement with a strong sibling ratio)
        # must stay untouched: E4 is not part of this candidate.
        detail = make_detail(primary=200, alt=100, ambiguity='section-disagreement')
        self.assertGreaterEqual(_ratio(200, 100), 1.4)
        self.assert_not_applied(detail)

    def test_swing_related_does_not_apply(self):
        detail = make_detail(primary=200, alt=100, ambiguity='swing-related')
        self.assertGreaterEqual(_ratio(200, 100), 1.4)
        self.assert_not_applied(detail)

    def test_low_confidence_and_refusal_shaped_details_pass_through(self):
        low = make_detail(primary=200, alt=100, ambiguity='none', confidence_label='low')
        self.assert_not_applied(low)
        refusal = make_detail(primary=None, alt=None, ambiguity='insufficient-evidence',
                              confidence_label='insufficient', confidence=0.0,
                              sections=[None], coverage=0.0)
        result = self.assert_not_applied(refusal)
        self.assertIsNone(result['bpm'])

    def test_boundary_just_below_1_4_does_not_apply(self):
        alt = _alt_at_boundary(200, below=True)
        ratio = _ratio(200, alt)
        self.assertLess(ratio, 1.4)
        self.assertGreater(ratio, 1.4 - 1e-6)
        self.assert_not_applied(make_detail(primary=200, alt=alt))

    def test_boundary_exactly_1_4_applies(self):
        # Constructed pair: ratio lands in [1.4, 1.4 + 1e-9] by analytic solve
        # plus 1e-12 nudges (see _alt_at_boundary), pinning the >= edge.
        alt = _alt_at_boundary(200, below=False)
        ratio = _ratio(200, alt)
        self.assertGreaterEqual(ratio, 1.4)
        self.assertLess(ratio, 1.4 + 1e-9)
        self.assertTrue(e1_applies(make_detail(primary=200, alt=alt)))

    def test_boundary_just_above_1_4_applies(self):
        alt = _alt_for_ratio(200, 1.405)
        self.assertGreater(_ratio(200, alt), 1.4)
        self.assertTrue(e1_applies(make_detail(primary=200, alt=alt)))

    def test_invalid_bpms_never_apply_or_raise(self):
        for bad in (0, -5, float('nan'), float('inf'), '120'):
            with self.subTest(primary=repr(bad)):
                self.assert_not_applied(make_detail(primary=bad, alt=100))
            with self.subTest(alt=repr(bad)):
                self.assert_not_applied(make_detail(primary=200, alt=bad))

    def test_non_dict_detail_never_applies_or_raises(self):
        for bad in (None, [], 'half-time', 42, 3.5):
            self.assertFalse(e1_applies(bad), repr(bad))

    def test_huge_int_bpm_never_applies_or_raises(self):
        # Regression (D1): a huge int primary/alt must yield False, not raise.
        self.assertFalse(e1_applies(make_detail(primary=10 ** 400, alt=100)))
        self.assertFalse(e1_applies(make_detail(primary=200, alt=10 ** 400)))

    def test_subnormal_bpm_never_applies_or_raises(self):
        # Regression (round-2 WARNING): subnormal primary or alt must yield
        # False without raising (log2 underflow in tempo_prior).
        self.assert_not_applied(make_detail(primary=5e-324, alt=100))
        self.assert_not_applied(make_detail(primary=200, alt=5e-324))
        self.assert_not_applied(make_detail(primary=1e-320, alt=100))

    def test_bool_bpm_detail_never_applies(self):
        # Detail-level bool BPMs (tempo_prior-level bool is covered above):
        # bool is an int subclass but is not a usable tempo reading.
        self.assert_not_applied(make_detail(primary=True, alt=100))
        self.assert_not_applied(make_detail(primary=200, alt=True))
        self.assert_not_applied(make_detail(primary=False, alt=100))


class ApplyE1Tests(unittest.TestCase):
    def test_swap_preserves_everything_else_and_input(self):
        detail = make_detail(primary=200, alt=100)
        snapshot = copy.deepcopy(detail)
        result = apply_e1(detail)
        self.assertEqual(detail, snapshot)                       # input not mutated
        self.assertNotIn('e1_applied', detail)
        self.assertIsNot(result, detail)
        self.assertEqual(result['bpm'], 100)                     # old alt promoted
        self.assertEqual(result['alt_bpm'], 200)                 # old primary demoted
        self.assertIs(result['e1_applied'], True)
        self.assertEqual(result['e1_original_bpm'], 200)
        for key in ('ambiguity', 'confidence_detail', 'candidates', 'contested',
                    'rescued', 'confidence', 'confidence_label', 'sections',
                    'section_times', 'coverage'):
            self.assertEqual(result[key], snapshot[key], key)
        # Shallow copy semantics: nested structures are shared, never rebuilt.
        self.assertIs(result['candidates'], detail['candidates'])
        self.assertIs(result['confidence_detail'], detail['confidence_detail'])

    def test_candidates_content_unchanged_after_apply(self):
        detail = make_detail(primary=200, alt=100)
        before = copy.deepcopy(detail['candidates'])
        apply_e1(detail)
        self.assertEqual(detail['candidates'], before)

    def test_applying_twice_is_idempotent_and_never_reswaps(self):
        once = apply_e1(make_detail(primary=200, alt=100))
        twice = apply_e1(once)
        self.assertEqual(twice, once)
        self.assertEqual(twice['bpm'], 100)
        self.assertEqual(twice['alt_bpm'], 200)
        self.assertIs(twice['e1_applied'], True)
        self.assertEqual(twice['e1_original_bpm'], 200)

    def test_apply_e1_none_is_none(self):
        self.assertIsNone(apply_e1(None))

    def test_apply_e1_huge_int_is_unapplied_copy_without_raising(self):
        # Regression (D1): apply path must not raise on a huge-int BPM either.
        detail = make_detail(primary=10 ** 400, alt=100)
        snapshot = copy.deepcopy(detail)
        result = apply_e1(detail)
        self.assertTrue(_deep_same(detail, snapshot))
        self.assertIsNot(result, detail)
        self.assertIs(result['e1_applied'], False)
        self.assertIsNone(result['e1_original_bpm'])
        self.assertEqual(result['bpm'], 10 ** 400)

    def test_apply_e1_subnormal_is_unapplied_copy_without_raising(self):
        # Regression (round-2 WARNING): apply path must not raise either.
        for detail in (make_detail(primary=5e-324, alt=100),
                       make_detail(primary=200, alt=5e-324),
                       make_detail(primary=1e-320, alt=100)):
            result = apply_e1(detail)
            self.assertIs(result['e1_applied'], False)
            self.assertIsNone(result['e1_original_bpm'])
            self.assertEqual(result['bpm'], detail['bpm'])
            self.assertEqual(result['alt_bpm'], detail['alt_bpm'])

    def test_forged_e1_applied_flag_gets_e1_original_bpm_default(self):
        # Regression (D2): the idempotent early return must guarantee the
        # e1_original_bpm key exists (setdefault semantics: preserve existing
        # value, None when absent), even for a hand-forged e1_applied=True.
        forged = {'bpm': 200, 'alt_bpm': 100, 'ambiguity': 'half-time', 'e1_applied': True}
        result = apply_e1(forged)
        self.assertIs(result['e1_applied'], True)
        self.assertIn('e1_original_bpm', result)
        self.assertIsNone(result['e1_original_bpm'])
        self.assertEqual(result['bpm'], 200)                 # early return: no swap
        self.assertNotIn('e1_original_bpm', forged)          # input untouched
        with_value = dict(forged, e1_original_bpm=123)
        self.assertEqual(apply_e1(with_value)['e1_original_bpm'], 123)

    def test_apply_e1_non_dict_returns_identical_object(self):
        # Pinned current behavior (brief unspecified, test-writer accepted):
        # non-dict, non-None input passes through as the identical object.
        for value in ([1, 2], 'half-time', 42):
            self.assertIs(apply_e1(value), value)

    def test_deleted_e1_applied_flag_reapply_does_not_reswap(self):
        # Pinned current behavior: deleting e1_applied after a real apply loses
        # the provenance marker, so re-applying evaluates the swapped detail
        # afresh — prior(200)/prior(100) < 1.4, hence no re-swap, and the
        # else-branch resets e1_original_bpm to None (200 provenance lost).
        applied = apply_e1(make_detail(primary=200, alt=100))
        del applied['e1_applied']
        again = apply_e1(applied)
        self.assertEqual(again['bpm'], 100)
        self.assertEqual(again['alt_bpm'], 200)
        self.assertIs(again['e1_applied'], False)
        self.assertIsNone(again['e1_original_bpm'])

    def test_non_applying_copy_is_shallow_identical_apart_from_e1_keys(self):
        detail = make_detail(primary=175, alt=88)
        result = apply_e1(detail)
        self.assertIs(result['candidates'], detail['candidates'])
        self.assertEqual({k: v for k, v in result.items()
                          if k not in ('e1_applied', 'e1_original_bpm')}, detail)


class SeededPropertyTests(unittest.TestCase):
    """S3-05 property sweep: 1000 seeded random details (valid/invalid mixes,
    extremes incl. NaN/inf/huge ints/subnormals, missing keys, ambiguity
    variants). Properties are the never-raises contract of the candidate:
    e1_applies/apply_e1 never raise on dict inputs, the input is never
    mutated, ambiguity/candidates and (when unapplied) bpm/alt_bpm are
    preserved, an applied result promotes the old alt and records it in
    e1_original_bpm, double-apply is idempotent, and dict outputs always
    carry e1_original_bpm. Generated details carry no forged e1_applied flag
    (that path is pinned separately above); the seed is the only randomness.
    """

    BPM_POOL = (None, 0, -5, 0.0, 5e-324, 1e-320, 1e308, float('inf'), float('-inf'),
                float('nan'), True, False, '120', 10 ** 400, -(10 ** 400), 10 ** 30,
                30, 60, 87.5, 88, 100, 110, 120.5, 140, 175, 200, 220, 300)
    AMBIGUITY_POOL = ('half-time', 'half-time', 'double-time', 'none',
                      'section-disagreement', 'swing-related',
                      'insufficient-evidence', 'banana', '', None, 42)

    def _random_detail(self, rng):
        detail = {}
        if rng.random() < 0.9:
            detail['bpm'] = rng.choice(self.BPM_POOL)
        if rng.random() < 0.9:
            detail['alt_bpm'] = rng.choice(self.BPM_POOL)
        if rng.random() < 0.9:
            detail['ambiguity'] = rng.choice(self.AMBIGUITY_POOL)
        detail['candidates'] = [{'bpm': detail.get('bpm'),
                                 'relationship': 'primary', 'score': 1.0}]
        detail['confidence'] = rng.choice((0.0, 0.5, 0.9))
        return detail

    def test_never_raises_and_preserves_invariants_over_1000_seeded_cases(self):
        import random
        rng = random.Random(20261209)
        for case in range(1000):
            detail = self._random_detail(rng)
            with self.subTest(case=case):
                snapshot = copy.deepcopy(detail)
                applies = e1_applies(detail)  # must never raise
                self.assertIsInstance(applies, bool)
                result = apply_e1(detail)     # must never raise on dict input
                self.assertIsInstance(result, dict)
                self.assertIsNot(result, detail)
                self.assertTrue(_deep_same(detail, snapshot), 'input mutated')
                self.assertIn('e1_original_bpm', result)
                self.assertIs(result['e1_applied'], applies)
                # Everything except bpm/alt_bpm/e1_* is preserved verbatim.
                for key, value in snapshot.items():
                    if key in ('bpm', 'alt_bpm'):
                        continue
                    self.assertIn(key, result)
                    self.assertTrue(_deep_same(result[key], value), key)
                if applies:
                    self.assertTrue(_deep_same(result['bpm'], snapshot['alt_bpm']))
                    self.assertTrue(_deep_same(result['alt_bpm'], snapshot['bpm']))
                    self.assertTrue(_deep_same(result['e1_original_bpm'], snapshot['bpm']))
                else:
                    self.assertIsNone(result['e1_original_bpm'])
                    for key in ('bpm', 'alt_bpm'):
                        if key in snapshot:
                            self.assertTrue(_deep_same(result[key], snapshot[key]), key)
                # Double-apply is idempotent (deep equality, NaN-safe).
                twice = apply_e1(result)
                self.assertTrue(_deep_same(twice, result), 'double-apply not idempotent')


if __name__ == '__main__':
    unittest.main()
