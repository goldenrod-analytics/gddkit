"""Cohort state: supplied one by one, or generated from a described distribution.

Species parameters are immutable and all variation lives in state. A cohort that
overwintered partly developed is one with a non-zero banked age, never one whose
stage requirement was shortened -- which is where this parts company with DDRP,
whose emergence distribution replaces a stage's requirement per cohort.

The user-facing specification is DDRP's, because that is what practitioners
already write. What it produces is banked ages.
"""

from __future__ import annotations

import copy
import warnings

import pytest

from gddkit import _biofix, _cohorts, _errors, _params

STAGE_REQUIREMENTS = (100.0, 50.0, 75.0, 120.0)
NAMES = ("first", "second", "third", "fourth", "fifth")


def acc() -> _params.AccumulationParams:
    return _params.AccumulationParams(
        base_temp=10.0,
        upper_temp=30.0,
        cutoff="horizontal",
        method="single_sine",
        biofix=_biofix.FixedDate(month=1, day=1),
    )


def ladder() -> _params.StageParams:
    accumulation = acc()
    return _params.StageParams(
        stage_requirements=STAGE_REQUIREMENTS,
        stage_names=NAMES,
        accumulation=accumulation,
        derived_against=accumulation.version,
    )


def cohort_set(*cohorts) -> _cohorts.CohortSet:
    return _cohorts.CohortSet(cohorts, stage_params=ladder())


# ------------------------------------------------------- cohorts one at a time


def test_a_cohort_is_frozen_and_compares_by_value() -> None:
    one = _cohorts.Cohort(stage="second", banked_age=30.0, weight=1.0)
    assert one == copy.deepcopy(one)
    with pytest.raises(AttributeError):
        one.weight = 0.5


def test_one_cohort_at_age_zero_is_the_published_model_case() -> None:
    """What a caller with a single published model has, and what the plain entry
    point builds for somebody who never mentions cohorts."""
    built = cohort_set(_cohorts.Cohort(stage="first", banked_age=0.0, weight=1.0))
    assert built.offsets == (0.0,)
    assert built.weights == (1.0,)


def test_a_stage_name_not_in_the_ladder_raises() -> None:
    with pytest.raises(_errors.CohortStateError) as caught:
        cohort_set(_cohorts.Cohort(stage="pupa", banked_age=0.0, weight=1.0))
    assert "pupa" in str(caught.value)


def test_a_banked_age_equal_to_its_stages_requirement_raises() -> None:
    """The boundary case, and the reason the whole check exists.

    A banked age equal to the second stage's requirement of 50 puts the cohort at
    the same offset as a fresh arrival in the third stage, and after the
    conversion to an offset nothing can tell them apart -- both read as the
    third. Quietly moving somebody's field observation into a stage they did not
    write is the kind of thing discovered a season later.
    """
    with pytest.raises(_errors.CohortStateError):
        cohort_set(_cohorts.Cohort(stage="second", banked_age=50.0, weight=1.0))


def test_a_banked_age_beyond_its_stages_requirement_raises() -> None:
    with pytest.raises(_errors.CohortStateError):
        cohort_set(_cohorts.Cohort(stage="second", banked_age=60.0, weight=1.0))


def test_a_banked_age_of_exactly_zero_is_valid() -> None:
    assert cohort_set(_cohorts.Cohort(stage="third", banked_age=0.0, weight=1.0)).offsets == (
        150.0,
    )


def test_a_negative_banked_age_raises() -> None:
    with pytest.raises(_errors.CohortStateError):
        cohort_set(_cohorts.Cohort(stage="first", banked_age=-1.0, weight=1.0))


def test_any_banked_age_is_allowed_in_the_final_stage() -> None:
    """It absorbs and has no requirement, so there is no bound to exceed."""
    built = cohort_set(_cohorts.Cohort(stage="fifth", banked_age=9999.0, weight=1.0))
    assert built.offsets == (345.0 + 9999.0,)


def test_a_negative_weight_raises() -> None:
    with pytest.raises(_errors.CohortStateError):
        cohort_set(
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=-0.5),
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=1.5),
        )


def test_weights_must_sum_to_one() -> None:
    with pytest.raises(_errors.CohortStateError) as caught:
        cohort_set(
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.4),
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.5),
        )
    assert "0.9" in str(caught.value)


def test_an_empty_cohort_set_raises() -> None:
    with pytest.raises(_errors.CohortStateError):
        cohort_set()


def test_a_stage_and_a_banked_age_become_one_offset() -> None:
    """A cohort is a starting position on the one axis the ladder lays out, so
    the engine adds the same amount to every cohort each day and nothing needs a
    per-cohort code path."""
    built = cohort_set(
        _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.5),
        _cohorts.Cohort(stage="second", banked_age=30.0, weight=0.5),
    )
    assert built.offsets == (0.0, 130.0)


def test_cohorts_may_sit_in_different_stages() -> None:
    """The case the design says drove the architecture, and the one DDRP's
    parameterisation cannot express: it overwinters everything in one stage."""
    built = cohort_set(
        _cohorts.Cohort(stage="first", banked_age=10.0, weight=0.5),
        _cohorts.Cohort(stage="third", banked_age=10.0, weight=0.5),
    )
    assert built.offsets == (10.0, 160.0)


# --------------------------------------------------- generated from a distribution


def distribution(**overrides) -> _cohorts.CohortSet:
    kwargs = {
        "stage_params": ladder(),
        "stage": "first",
        "quantity": "emergence_time",
        "shape": "normal",
        "mean": 50.0,
        "variance": 100.0,
        "bounds": (1.0, 99.0),
        "count": 5,
    }
    kwargs.update(overrides)
    return _cohorts.CohortSet.from_distribution(**kwargs)


def test_the_caller_must_say_which_quantity_the_distribution_describes() -> None:
    """No default, because the two readings are opposite ends of the stage.

    An emergence time of 10 in a stage requiring 100 is a cohort with 90 banked
    and nearly finished; a banked age of 10 is one that has barely started.
    Guessing wrong puts the whole population at the wrong end, silently.
    """
    with pytest.raises(TypeError):
        _cohorts.CohortSet.from_distribution(
            stage_params=ladder(),
            stage="first",
            shape="normal",
            mean=50.0,
            variance=100.0,
            bounds=(1.0, 99.0),
            count=5,
        )
    with pytest.raises(_errors.ParameterError):
        distribution(quantity="something_else")


def test_the_two_spellings_are_mirror_images_of_each_other() -> None:
    """banked_age = requirement - emergence_time, exactly."""
    by_emergence = distribution(quantity="emergence_time", mean=30.0)
    by_banked = distribution(quantity="banked_age", mean=70.0)
    for left, right in zip(by_emergence.offsets, reversed(by_banked.offsets), strict=True):
        assert left == pytest.approx(right, abs=1e-9)


def test_generated_values_outside_the_stage_raise_at_either_end() -> None:
    """The generated cohorts have to pass the same checks a supplied one would.

    The two spellings bound the same interval from opposite ends, so the end that
    is inclusive swaps. A banked age satisfies 0 <= b < R: zero means "has not
    started" and is fine, the requirement itself is the refused boundary case
    where a cohort is indistinguishable from a fresh arrival in the next stage.
    An emergence time satisfies 0 < e <= R: the requirement means "has not
    started" and is fine, zero means "already finished" and is the refused one.
    """
    # Comfortably inside, both spellings.
    assert distribution(quantity="emergence_time", mean=50.0).weights
    assert distribution(quantity="banked_age", mean=50.0).weights

    # Banked ages reaching the requirement of the first stage, which is 100.
    with pytest.raises(_errors.ParameterError):
        distribution(quantity="banked_age", mean=95.0, variance=100.0, bounds=(80.0, 130.0))

    # Emergence times reaching zero.
    with pytest.raises(_errors.ParameterError):
        distribution(quantity="emergence_time", mean=5.0, variance=100.0, bounds=(-20.0, 30.0))


def test_a_distribution_reaching_outside_the_stage_raises() -> None:
    """Rather than silently clipping, which would hand back a population quietly
    different from the one the caller described."""
    with pytest.raises(_errors.ParameterError):
        distribution(bounds=(1.0, 500.0), mean=250.0)


def test_the_weights_sum_to_one() -> None:
    """DDRP trims the tails and never rescales, so its weights sum to about 0.99.
    Ours are proportions of the population being modelled, and the trimmed tails
    are not being modelled, so they are renormalised."""
    assert sum(distribution().weights) == pytest.approx(1.0, abs=1e-12)


def test_the_requested_count_is_the_count_returned() -> None:
    for count in (1, 2, 5, 9):
        assert len(distribution(count=count).weights) == count


def test_banked_ages_are_distinct_bin_midpoints() -> None:
    offsets = distribution(quantity="banked_age").offsets
    assert list(offsets) == sorted(offsets), "banked ages ascend with the bins"
    assert len(set(offsets)) == len(offsets)


def test_describing_emergence_times_reverses_the_order() -> None:
    """banked_age = requirement - emergence_time, so the cohort that emerges
    soonest is the one that has banked the most."""
    offsets = distribution(quantity="emergence_time").offsets
    assert list(offsets) == sorted(offsets, reverse=True)


def test_a_normal_distribution_is_symmetric_about_its_mean() -> None:
    weights = distribution(quantity="banked_age", mean=50.0, count=5).weights
    for left, right in zip(weights, reversed(weights), strict=True):
        assert left == pytest.approx(right, abs=1e-6)


def test_a_larger_variance_spreads_the_cohorts_wider() -> None:
    narrow = distribution(variance=25.0).offsets
    wide = distribution(variance=400.0).offsets
    assert (max(wide) - min(wide)) > (max(narrow) - min(narrow))


def test_lognormal_is_supported_and_is_not_symmetric() -> None:
    weights = distribution(shape="lognormal").weights
    assert sum(weights) == pytest.approx(1.0, abs=1e-12)
    assert weights[0] != pytest.approx(weights[-1], abs=1e-6)


def test_an_unknown_shape_raises_and_lists_the_supported_ones() -> None:
    with pytest.raises(_errors.ParameterError) as caught:
        distribution(shape="skewed_normal")
    message = str(caught.value)
    assert "normal" in message and "lognormal" in message


def test_the_trim_fraction_defaults_to_ninety_nine_percent_and_is_settable() -> None:
    """DDRP hardcodes it, and its own comment says it should be an input."""
    assert distribution().keep == pytest.approx(0.99)
    assert distribution(keep=0.95).keep == pytest.approx(0.95)


def test_a_wider_trim_reaches_further_into_the_tails() -> None:
    tight = distribution(keep=0.50).offsets
    loose = distribution(keep=0.99).offsets
    assert (max(loose) - min(loose)) > (max(tight) - min(tight))


def test_every_generated_cohort_passes_the_checks_a_supplied_one_would() -> None:
    """The generator cannot produce something the constructor would refuse."""
    generated = distribution(count=9)
    rebuilt = _cohorts.CohortSet(generated.cohorts, stage_params=ladder())
    assert rebuilt.offsets == generated.offsets


# ----------------------------------------------------------- the cohort count


def test_more_than_twelve_cohorts_warns_without_refusing() -> None:
    """The work is boundaries x cohorts x days, so it multiplies. And the ladder
    is a step function, so a finer discretisation converges -- past a handful,
    more cohorts buy precision the input distribution cannot justify.

    A warning rather than a refusal, because the one good reason to ask for fifty
    is checking that eight was enough.
    """
    with pytest.warns(_errors.CohortCountWarning) as recorded:
        built = distribution(count=_cohorts.MAX_UNWARNED_COHORTS + 1)
    assert len(built.weights) == _cohorts.MAX_UNWARNED_COHORTS + 1
    assert str(_cohorts.MAX_UNWARNED_COHORTS + 1) in str(recorded[0].message)


def test_the_documented_threshold_and_below_does_not_warn() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        distribution(count=_cohorts.MAX_UNWARNED_COHORTS)


def test_supplying_many_cohorts_by_hand_warns_the_same_way() -> None:
    """The cost does not depend on how the cohorts were built."""
    many = tuple(
        _cohorts.Cohort(stage="first", banked_age=float(i), weight=1.0 / 20.0) for i in range(20)
    )
    with pytest.warns(_errors.CohortCountWarning):
        _cohorts.CohortSet(many, stage_params=ladder())


def test_the_threshold_is_a_documented_constant() -> None:
    """So a caller can read it rather than discover it by tripping over it."""
    assert _cohorts.MAX_UNWARNED_COHORTS == 12
