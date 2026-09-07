"""The stage ladder: where a cumulative total puts a cohort.

Development is one running total and a cohort is a constant added to it, so a
stage is a range on one number rather than something to track. Nothing is ever
subtracted, which is why a remainder cannot be discarded at a transition.

The subtle test in this file is the missing-value one. A missing total compares
false against every boundary, and so does the reversed comparison -- so counting
boundaries passed returns zero, a perfectly valid stage index, and a masked cell
reports the first life stage confidently.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

from conftest import INPUT_FORMS, ComputeSpy, is_chunked, to_numpy
from gddkit import _cohorts, _engine, _errors, _params

STAGE_REQUIREMENTS = (100.0, 50.0, 75.0, 120.0)  # boundaries at 100, 150, 225, 345
NAMES = ("first", "second", "third", "fourth", "fifth")


def acc() -> _params.AccumulationParams:
    return _params.AccumulationParams(base_temp=10.0, method="single_sine")


def ladder(**overrides) -> _params.StageParams:
    accumulation = acc()
    kwargs = {
        "stage_requirements": STAGE_REQUIREMENTS,
        "stage_names": NAMES,
        "accumulation": accumulation,
        "derived_against": accumulation.version,
    }
    kwargs.update(overrides)
    return _params.StageParams(**kwargs)


def one_cohort(stage="first", banked_age=0.0):
    return _cohorts.CohortSet(
        (_cohorts.Cohort(stage=stage, banked_age=banked_age, weight=1.0),), stage_params=ladder()
    )


def stage_index(totals, cohorts=None, params=None):
    return to_numpy(
        _engine.stage_index(
            np.asarray(totals, dtype=float), stage_params=params or ladder(), cohorts=cohorts
        )
    )


# ----------------------------------------------------------- counting boundaries


def test_a_total_below_the_first_boundary_is_the_first_stage() -> None:
    assert list(stage_index([0.0, 50.0, 99.0])) == [0, 0, 0]


def test_each_boundary_passed_advances_one_stage() -> None:
    assert list(stage_index([100.0, 150.0, 225.0, 345.0])) == [1, 2, 3, 4]


def test_a_total_above_the_last_boundary_is_the_final_stage() -> None:
    """The final stage absorbs: no heat takes a cohort out of it."""
    assert list(stage_index([345.0, 1000.0, 99999.0])) == [4, 4, 4]


def test_a_cohort_exactly_on_a_boundary_has_crossed_it() -> None:
    """The comparison is >=, settled by reading DDRP rather than by choosing.

    Exact landings are not negligible: published thresholds are whole numbers, and
    a cold spell contributes daily values of exactly zero, so a total that lands
    on a boundary sits there unchanged for days. Under a strict comparison such a
    cell would stay a stage behind for the whole cold spell.
    """
    assert stage_index([100.0])[0] == 1
    assert stage_index([99.999999])[0] == 0


# ------------------------------------------------------- the missing-value repair


def test_a_missing_total_is_unknown_and_not_the_first_stage() -> None:
    """The failure this whole repair exists to prevent.

    Missing compares false against every boundary, and reversing the comparison
    does not help -- `missing >= 150` is false and so is `missing < 150`. For a
    real number exactly one of those is true, so a false here means "no answer"
    rather than "below the boundary". A boolean cannot carry that, so counting
    returns zero and the cell arrives as the first life stage.
    """
    got = stage_index([5.0, np.nan, 300.0])
    assert got[0] == 0
    assert got[1] == _engine.UNKNOWN, "a masked cell was reported as a real stage"
    assert got[2] == 3


def test_the_repair_leaves_every_real_answer_alone() -> None:
    totals = [0.0, 100.0, 160.0, 350.0]
    with_hole = [0.0, 100.0, np.nan, 160.0, 350.0]
    clean = list(stage_index(totals))
    repaired = list(stage_index(with_hole))
    assert repaired == [clean[0], clean[1], _engine.UNKNOWN, clean[2], clean[3]]


def test_unknown_is_minus_two_in_the_stage_index_as_well_as_in_a_crossing() -> None:
    """Changed from -1 on 2026-09-06 so the two outputs agree. A caller reads them
    side by side, and -1 meaning "unknown" in one and "never crossed" in the other
    is a distinction nothing would flag."""
    assert _engine.UNKNOWN == -2


def test_a_cell_absent_all_season_stays_unknown_all_season() -> None:
    """Ordinary rather than an error. Every gridded product is absent outside its
    domain -- ocean, beyond a boundary, outside a mask the caller applied -- and on
    a continental grid that is a large fraction of the cells."""
    got = stage_index([np.nan] * 5)
    assert (got == _engine.UNKNOWN).all()


def test_a_cell_missing_from_mid_season_is_unknown_from_there_on() -> None:
    """Not carried forward at its last known stage, which would be a fill -- and
    would keep asserting a stage for months on the strength of no data."""
    got = stage_index([50.0, 120.0, np.nan, np.nan])
    assert list(got) == [0, 1, _engine.UNKNOWN, _engine.UNKNOWN]


def test_the_stage_index_is_an_integer_array() -> None:
    """A category wearing an integer, not a measurement. Making it floating point
    to gain a missing value would cost four times the memory, and on a continental
    grid the unknown cells are most of them."""
    got = _engine.stage_index(np.array([0.0, 100.0]), stage_params=ladder(), cohorts=one_cohort())
    assert np.issubdtype(np.asarray(got).dtype, np.integer)


# ------------------------------------------------------------------- cohorts


def test_one_cohort_at_offset_zero_reproduces_a_bare_accumulator() -> None:
    """Simple accumulation is this engine with one cohort. It is not a separate
    function, a fast path, or a simpler sibling."""
    totals = [0.0, 100.0, 160.0, 350.0]
    assert list(stage_index(totals, cohorts=one_cohort())) == list(stage_index(totals))


def test_a_cohort_with_a_banked_age_reaches_every_boundary_earlier_by_that_amount() -> None:
    """A cohort that overwintered partly developed starts partway along. One
    already in the second stage with 30 banked sits at 130 before the season
    begins, and both advance by the same amount each day."""
    fresh = one_cohort()
    started = one_cohort(stage="second", banked_age=30.0)
    assert stage_index([0.0], cohorts=fresh)[0] == 0
    assert stage_index([0.0], cohorts=started)[0] == 1
    assert stage_index([20.0], cohorts=started)[0] == 2  # 130 + 20 reaches 150


def test_the_weighted_distribution_sums_to_one_wherever_the_cell_is_known() -> None:
    cohorts = _cohorts.CohortSet(
        (
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.25),
            _cohorts.Cohort(stage="second", banked_age=10.0, weight=0.5),
            _cohorts.Cohort(stage="third", banked_age=5.0, weight=0.25),
        ),
        stage_params=ladder(),
    )
    got = to_numpy(
        _engine.stage_distribution(
            np.array([0.0, 80.0, 200.0]), stage_params=ladder(), cohorts=cohorts
        )
    )
    np.testing.assert_allclose(got.sum(axis=-1), 1.0, atol=1e-12)


def test_with_one_cohort_all_the_weight_is_in_one_stage() -> None:
    """Which is what lets the plain entry point project a distribution to a stage
    index without computing anything of its own."""
    got = to_numpy(
        _engine.stage_distribution(np.array([160.0]), stage_params=ladder(), cohorts=one_cohort())
    )
    assert sorted(got[0].tolist()) == [0.0, 0.0, 0.0, 0.0, 1.0]


def test_a_remainder_crosses_a_transition_because_nothing_is_subtracted() -> None:
    """Requirements insists a cohort finishing a stage partway through a day
    carries the excess forward. Nothing is ever subtracted from the running total,
    so nothing can be discarded and the compounding lag cannot occur.

    A cohort that lands 10 past a boundary is 10 into the next stage, not 0.
    """
    got = to_numpy(
        _engine.stage_distribution(np.array([160.0]), stage_params=ladder(), cohorts=one_cohort())
    )
    assert got[0][2] == pytest.approx(1.0)  # 160 is 10 past the boundary at 150
    still_behind = stage_index([149.0], cohorts=one_cohort())[0]
    assert still_behind == 1


def test_cohorts_in_different_stages_advance_by_the_same_amount() -> None:
    """Equal advance, different starting points, different finishes. The case the
    architecture was chosen for."""
    early = one_cohort(stage="first", banked_age=0.0)
    late = one_cohort(stage="third", banked_age=0.0)
    assert stage_index([100.0], cohorts=early)[0] == 1
    assert stage_index([100.0], cohorts=late)[0] == 3  # 150 + 100 = 250, past 225


def test_a_dense_stage_index_refuses_more_than_one_cohort() -> None:
    """There is no single stage index for a population spread across several.

    The design calls this output "meaningful for one cohort"; asking it of many
    would have to pick one silently or invent an average of a category. The
    weighted distribution is the answer for that case.
    """
    two = _cohorts.CohortSet(
        (
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.5),
            _cohorts.Cohort(stage="third", banked_age=0.0, weight=0.5),
        ),
        stage_params=ladder(),
    )
    with pytest.raises(_errors.GddkitError):
        _engine.stage_index(np.array([0.0, 100.0]), stage_params=ladder(), cohorts=two)


# ------------------------------------------------------------------ warnings


def test_clearing_more_than_one_stage_in_a_day_warns_and_never_raises() -> None:
    """A short stage and a hot day can do this honestly. Whether it is wrong
    depends on how finely the caller divided their species' development, which is
    their business rather than ours."""
    totals = np.array([0.0, 400.0])  # straight past four boundaries
    with pytest.warns(_errors.StageAdvanceWarning):
        got = to_numpy(_engine.stage_index(totals, stage_params=ladder(), cohorts=one_cohort()))
    assert list(got) == [0, 4]


def test_the_warning_reports_what_was_observed_and_names_no_cause() -> None:
    """Not that the ladder is too fine -- that is an inference, and the inference
    was wrong the first time somebody made it next door."""
    with pytest.warns(_errors.StageAdvanceWarning) as recorded:
        _engine.stage_index(np.array([0.0, 400.0]), stage_params=ladder(), cohorts=one_cohort())
    message = str(recorded[0].message).lower()
    assert "4" in message, "it must say how many stages were cleared"
    for inference in ("too fine", "wrong", "should"):
        assert inference not in message, f"the message names a cause: {inference!r}"


def test_advancing_one_stage_at_a_time_does_not_warn() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _engine.stage_index(
            np.array([0.0, 100.0, 150.0, 225.0, 345.0]), stage_params=ladder(), cohorts=one_cohort()
        )


# --------------------------------------------------------- every input form


def test_every_input_form_gives_the_same_stages() -> None:
    totals = np.array([0.0, 100.0, np.nan, 250.0, 400.0])
    results = {
        name: to_numpy(
            _engine.stage_index(form(totals), stage_params=ladder(), cohorts=one_cohort())
        )
        for name, form in INPUT_FORMS.items()
    }
    for name, values in results.items():
        np.testing.assert_array_equal(
            values, results["plain"], err_msg=f"{name} disagrees with the plain-array result"
        )


@pytest.mark.parametrize("form_name", ["chunked", "labeled_chunked"])
def test_a_chunked_input_is_never_evaluated(form_name: str) -> None:
    totals = np.array([0.0, 100.0, np.nan, 250.0, 400.0])
    with ComputeSpy() as spy:
        got = _engine.stage_index(
            INPUT_FORMS[form_name](totals), stage_params=ladder(), cohorts=one_cohort()
        )
    assert not spy.evaluated
    assert is_chunked(got)


# --------------------------------------------- a distribution for an absent cell
#
# `stage_index` repairs a missing total to the reserved value and the
# distribution did not: it multiplied each share by whether the cell was known,
# which sends an absent cell to zero rather than to missing. Zero is a number a
# caller will believe. On a continental grid it is also the ordinary state of
# most of the array, because every cell outside the domain is absent, so a caller
# checking that the weights sum to one gets False for the sea.
#
# The idiom the design prescribes is `+ (total - total)`, which is zero wherever
# the total is a real number and missing wherever it is not. `stage_index` uses
# it; this is the same repair spelled the same way.


def distribution(totals, cohorts=None, params=None):
    return to_numpy(
        _engine.stage_distribution(
            np.asarray(totals, dtype=float),
            stage_params=params or ladder(),
            cohorts=cohorts,
        )
    )


def test_an_absent_cell_has_no_distribution_rather_than_an_empty_one() -> None:
    """Missing, not zero. Requirements is explicit: NaN in, NaN out."""
    got = distribution([np.nan], cohorts=one_cohort())
    assert np.isnan(got[0]).all(), f"expected every stage to be missing, got {got[0]}"


def test_an_absent_cell_does_not_sum_to_zero() -> None:
    """The failure a caller actually meets: a row that sums to 0.0 looks like a
    population that vanished, and sums to 1.0 everywhere it is real."""
    got = distribution([np.nan], cohorts=one_cohort())
    assert not np.isclose(np.nansum(got[0]), 0.0) or np.isnan(got[0]).all()


def test_missingness_is_per_day_and_not_per_cell() -> None:
    """A cell that goes absent partway through keeps its real answers for the days
    it had, exactly as the stage index does."""
    got = distribution([0.0, 160.0, np.nan, np.nan], cohorts=one_cohort())
    np.testing.assert_allclose(got[0].sum(), 1.0)
    np.testing.assert_allclose(got[1].sum(), 1.0)
    assert np.isnan(got[2]).all()
    assert np.isnan(got[3]).all()


def test_an_absent_cell_does_not_disturb_its_neighbour() -> None:
    """The ocean-cell case. The repair must not leak across cells."""
    totals = np.array([[np.nan, 160.0], [np.nan, 400.0]])
    got = to_numpy(_engine.stage_distribution(totals, stage_params=ladder(), cohorts=one_cohort()))
    assert np.isnan(got[0, 0]).all(), "the absent cell"
    np.testing.assert_allclose(got[0, 1].sum(), 1.0, err_msg="its neighbour")
    np.testing.assert_allclose(got[1, 1].sum(), 1.0)


def test_the_distribution_and_the_stage_index_agree_about_where_there_is_no_answer() -> None:
    """The test that stops the two repairs drifting apart again. They are the same
    question asked of two outputs, and they were answered differently.
    """
    totals = np.array([0.0, np.nan, 200.0, np.nan])
    shares = distribution(totals, cohorts=one_cohort())
    indices = stage_index(totals, cohorts=one_cohort())

    unknown_in_index = indices == _engine.UNKNOWN
    unknown_in_shares = np.isnan(shares).all(axis=-1)
    np.testing.assert_array_equal(
        unknown_in_shares,
        unknown_in_index,
        "the distribution and the stage index disagree about which days are unknown",
    )


def test_a_known_cell_still_sums_to_one_with_several_cohorts() -> None:
    """The repair must not cost the property the distribution exists to have."""
    cohorts = _cohorts.CohortSet(
        (
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.25),
            _cohorts.Cohort(stage="second", banked_age=10.0, weight=0.5),
            _cohorts.Cohort(stage="third", banked_age=5.0, weight=0.25),
        ),
        stage_params=ladder(),
    )
    got = distribution([0.0, 80.0, 200.0], cohorts=cohorts)
    np.testing.assert_allclose(got.sum(axis=-1), 1.0, atol=1e-12)


def test_a_missing_day_is_missing_for_every_cohort() -> None:
    """Not partially missing. A cohort whose share happens to be zero there is
    indistinguishable from one whose share is unknown, so all of them go."""
    cohorts = _cohorts.CohortSet(
        (
            _cohorts.Cohort(stage="first", banked_age=0.0, weight=0.5),
            _cohorts.Cohort(stage="third", banked_age=5.0, weight=0.5),
        ),
        stage_params=ladder(),
    )
    got = distribution([np.nan], cohorts=cohorts)
    assert np.isnan(got[0]).all()


def test_the_distribution_counts_boundaries_once_per_cohort_not_once_per_stage() -> None:
    """The docstring and the guide both tell users the work is boundaries times
    cohorts times days. It was stages times that, because the count was
    recomputed inside the stage loop although it does not depend on the stage --
    60 passes for twelve cohorts and four boundaries where twelve will do.
    """
    cohorts = _cohorts.CohortSet(
        tuple(
            _cohorts.Cohort(stage="first", banked_age=float(age), weight=1.0 / 4.0)
            for age in (0.0, 10.0, 20.0, 30.0)
        ),
        stage_params=ladder(),
    )
    calls = 0
    real = _engine._count_passed

    def counting(*args, **kwargs):
        nonlocal calls
        calls += 1
        return real(*args, **kwargs)

    _engine._count_passed = counting
    try:
        _engine.stage_distribution(
            np.array([0.0, 160.0, 400.0]), stage_params=ladder(), cohorts=cohorts
        )
    finally:
        _engine._count_passed = real

    assert calls == len(cohorts.cohorts), (
        f"expected one pass per cohort ({len(cohorts.cohorts)}), got {calls} -- "
        f"the count does not depend on the stage, so recomputing it inside the "
        f"stage loop multiplies the work by the number of stages"
    )
