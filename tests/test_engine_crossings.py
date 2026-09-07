"""Crossing times: when a boundary was first passed, and the two ways there is
no answer.

"Never crossed", "crossed on this date" and "cannot say" are three different
things. The first consumer learned the first distinction and wrote it down: this
stage does not occur here this year is not it occurs in December, and a rule that
fires on the second is wrong. A cell whose input was absent adds the third.

A date array cannot hold three answers -- it has exactly one empty value and we
need two that are not dates -- and it does not exist on two of the three input
types. So the answer is a day number.
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import INPUT_FORMS, ComputeSpy, is_chunked, to_numpy
from gddkit import _cohorts, _engine, _params

STAGE_REQUIREMENTS = (100.0, 50.0, 75.0, 120.0)  # boundaries at 100, 150, 225, 345
NAMES = ("first", "second", "third", "fourth", "fifth")


def acc() -> _params.AccumulationParams:
    return _params.AccumulationParams(base_temp=10.0, method="single_sine")


def ladder(events=()) -> _params.StageParams:
    accumulation = acc()
    return _params.StageParams(
        stage_requirements=STAGE_REQUIREMENTS,
        stage_names=NAMES,
        accumulation=accumulation,
        derived_against=accumulation.version,
        events=events,
    )


def one_cohort(banked_age=0.0, params=None):
    """A fresh cohort at the start of whichever ladder it is given."""
    params = params or ladder()
    return _cohorts.CohortSet(
        (_cohorts.Cohort(stage=params.stage_names[0], banked_age=banked_age, weight=1.0),),
        stage_params=params,
    )


def crossings(totals, params=None, cohorts=None):
    """One cohort's row of the crossing output.

    The output carries a cohort axis first, and every test below this line is
    about a single cohort, so the row is what they mean. Tests about the axis
    itself call the engine directly.
    """
    params = params or ladder()
    return to_numpy(
        _engine.crossings(
            np.asarray(totals, dtype=float),
            stage_params=params,
            cohorts=cohorts or one_cohort(params=params),
        )
    )[0]


# ------------------------------------------------------------- the day number


def test_a_crossing_is_a_day_number_counted_from_the_start_of_accumulation() -> None:
    """Not a date. A caller wanting one adds the count to the accumulation start,
    which the output already carries."""
    got = crossings([0.0, 50.0, 120.0, 200.0, 400.0])
    assert got[0] == 2  # boundary 100 first passed on day 2
    assert got[1] == 3  # boundary 150 on day 3
    assert got[2] == 4  # boundary 225 on day 4
    assert got[3] == 4  # boundary 345 on the same day


def test_the_crossing_is_the_first_day_the_boundary_is_passed() -> None:
    got = crossings([0.0, 100.0, 100.0, 100.0])
    assert got[0] == 1, "the first day, not the last"


def test_a_boundary_reached_on_the_final_day_reports_that_day() -> None:
    """The final day never stands in for anything."""
    got = crossings([0.0, 50.0, 99.0, 100.0])
    assert got[0] == 3


def test_a_crossing_never_un_fires() -> None:
    """Daily values are floored at zero so a total only climbs, which makes "the
    first day it passed" and "is it past now" the same question. Every crossing
    output is built on that."""
    totals = np.array([0.0, 120.0, 130.0, 400.0])
    got = crossings(totals)
    passed_at_end = totals[-1] >= np.array(ladder().boundaries)
    assert np.all((got >= 0) == passed_at_end)


# --------------------------------------------------------- the three answers


def test_a_boundary_never_reached_reports_never_crossed() -> None:
    """Not December, and not the final day. This stage does not occur here this
    year, and a rule that fires on a fabricated date is wrong."""
    got = crossings([0.0, 10.0, 20.0])
    assert (got == _engine.NEVER_CROSSED).all()


def test_a_cell_with_no_data_reports_unknown_rather_than_never_crossed() -> None:
    """It has not failed to cross. Reporting "cannot say" as one of the definite
    answers is the mistake pitfalls.md records."""
    got = crossings([np.nan, np.nan, np.nan])
    assert (got == _engine.UNKNOWN).all()


def test_the_three_answers_are_distinct_values() -> None:
    assert _engine.NEVER_CROSSED == -1
    assert _engine.UNKNOWN == -2
    assert _engine.NEVER_CROSSED != _engine.UNKNOWN


def test_neither_reserved_value_reuses_a_day_number() -> None:
    """A day number cannot be negative, so nothing the data could produce collides
    with either -- which is the property pitfalls.md finds missing in sentinels
    that go wrong."""
    got = crossings([0.0, 400.0])
    assert all(value >= 0 or value in (_engine.NEVER_CROSSED, _engine.UNKNOWN) for value in got)


def test_a_hole_before_a_crossing_makes_it_unknown_not_late() -> None:
    """The cumulative total is missing from the hole onward, so the boundary was
    never observably passed and the honest answer is that we cannot say."""
    got = crossings([0.0, 50.0, np.nan, np.nan])
    assert (got == _engine.UNKNOWN).all()


def test_a_boundary_crossed_before_a_later_hole_still_reports_its_day() -> None:
    got = crossings([0.0, 120.0, np.nan, np.nan])
    assert got[0] == 1, "boundary 100 was passed on day 1, before the data ran out"
    assert got[1] == _engine.UNKNOWN


# ---------------------------------------------------------------- the shape


def test_the_output_always_carries_a_boundary_dimension() -> None:
    """Even for one boundary. Never let the shape of an answer depend on how many
    things were requested -- the single-item branch is the one nobody exercises."""
    accumulation = acc()
    single = _params.StageParams(
        stage_requirements=(100.0,),
        stage_names=("before", "after"),
        accumulation=accumulation,
        derived_against=accumulation.version,
    )
    got = crossings([0.0, 150.0], params=single, cohorts=one_cohort(params=single))
    assert got.shape == (1,), f"expected a boundary axis of length 1, got {got.shape}"


def test_crossings_are_monotone_across_boundaries() -> None:
    """Boundary three is reached no later than boundary four, so differencing
    consecutive crossings gives how long each stage lasted -- and that is always
    valid for stage boundaries."""
    got = crossings([0.0, 110.0, 160.0, 240.0, 400.0])
    real = [value for value in got if value >= 0]
    assert real == sorted(real)


def test_a_grid_is_not_special() -> None:
    """time is the only dimension this library names; every other one comes out
    with the shape it went in with."""
    totals = np.array([[0.0, 0.0], [120.0, 10.0], [400.0, 20.0]])
    got = to_numpy(_engine.crossings(totals, stage_params=ladder(), cohorts=one_cohort()))
    assert got.shape == (1, 4, 2), f"expected cohorts x boundaries x cells, got {got.shape}"
    assert got[0, 0, 0] == 1
    assert got[0, 0, 1] == _engine.NEVER_CROSSED


# ----------------------------------------------------------------- events


def test_events_come_back_as_their_own_output() -> None:
    """A stage boundary and an event are the same thing to the engine -- a named
    position, and the first day a cell passed it. They stay separate because the
    two carry different guarantees."""
    params = ladder(events=(_params.IntoStage("hatch", stage="first", degree_days=80.0),))
    got = to_numpy(
        _engine.event_crossings(
            np.array([0.0, 50.0, 90.0]), stage_params=params, cohorts=one_cohort(params=params)
        )
    )
    assert got.shape == (1, 1)
    assert got[0, 0] == 2


def test_both_outputs_exist_even_when_no_events_are_defined() -> None:
    """An empty axis rather than a missing output. A shape that depends on how
    many things were asked for is the thing already refused above."""
    got = to_numpy(
        _engine.event_crossings(np.array([0.0, 400.0]), stage_params=ladder(), cohorts=one_cohort())
    )
    assert got.shape == (1, 0)


def test_events_are_not_merged_into_the_boundary_axis() -> None:
    """Differencing a merged axis would look like stage durations and would not
    be -- an invariant that stopped being a property of the array and became a
    property of a subset the array does not mark."""
    params = ladder(events=(_params.IntoStage("hatch", stage="first", degree_days=80.0),))
    cohorts = one_cohort(params=params)
    totals = np.array([0.0, 90.0, 400.0])
    stages = to_numpy(_engine.crossings(totals, stage_params=params, cohorts=cohorts))
    events = to_numpy(_engine.event_crossings(totals, stage_params=params, cohorts=cohorts))
    assert stages.shape == (1, len(STAGE_REQUIREMENTS))
    assert events.shape == (1, 1)


def test_an_event_inside_a_stage_matches_a_ladder_that_splits_that_stage() -> None:
    """The design calls this a test rather than a hope.

    An event 80 into a 100 degree-day stage and a ladder cutting that stage into
    80 and 20 are two ways of saying one thing. If they disagree, one of the two
    representations is wrong -- and unlike the stepping loop, these differ in what
    the parameter object holds and in which output answers, so this is not the
    code checking itself.
    """
    totals = np.array([0.0, 40.0, 85.0, 400.0])

    anchored = ladder(events=(_params.IntoStage("hatch", stage="first", degree_days=80.0),))
    by_event = to_numpy(
        _engine.event_crossings(totals, stage_params=anchored, cohorts=one_cohort(params=anchored))
    )

    accumulation = acc()
    split = _params.StageParams(
        stage_requirements=(80.0, 20.0, 50.0, 75.0, 120.0),
        stage_names=("first-a", "first-b", "second", "third", "fourth", "fifth"),
        accumulation=accumulation,
        derived_against=accumulation.version,
    )
    by_boundary = to_numpy(
        _engine.crossings(totals, stage_params=split, cohorts=one_cohort(params=split))
    )

    assert by_event[0, 0] == by_boundary[0, 0], "the event and the boundary name the same day"


# --------------------------------------------------------- every input form


def test_every_input_form_gives_the_same_crossings() -> None:
    totals = np.array([0.0, 120.0, np.nan, 400.0])
    results = {
        name: to_numpy(_engine.crossings(form(totals), stage_params=ladder(), cohorts=one_cohort()))
        for name, form in INPUT_FORMS.items()
    }
    for name, values in results.items():
        np.testing.assert_array_equal(
            values, results["plain"], err_msg=f"{name} disagrees with the plain-array result"
        )


@pytest.mark.parametrize("form_name", ["chunked", "labeled_chunked"])
def test_a_chunked_input_is_never_evaluated(form_name: str) -> None:
    totals = np.array([0.0, 120.0, np.nan, 400.0])
    with ComputeSpy() as spy:
        got = _engine.crossings(
            INPUT_FORMS[form_name](totals), stage_params=ladder(), cohorts=one_cohort()
        )
    assert not spy.evaluated
    assert is_chunked(got)


# --------------------------------------------------------- the cohort axis
#
# The library exists to model a population spread across several cohorts, so an
# output that answers for one of them is not a smaller answer -- it is the wrong
# one. Both crossing functions took `offsets[0]`, which is a correct line in
# `stage_index`, where a refusal runs first and guarantees there is only one.
# Copied here, with no refusal ahead of it, it silently means "first" instead of
# "only".


def two_cohorts(params=None):
    """One cohort partway through the second stage, one fresh at the start.

    Their offsets are 120 and 0, so they cross every boundary on different days
    and a result that quietly answers for one of them cannot pass by coincidence.
    """
    params = params or ladder()
    return _cohorts.CohortSet(
        (
            _cohorts.Cohort(stage=params.stage_names[1], banked_age=20.0, weight=0.4),
            _cohorts.Cohort(stage=params.stage_names[0], banked_age=0.0, weight=0.6),
        ),
        stage_params=params,
    )


SPREAD = [0.0, 60.0, 130.0, 210.0, 300.0, 400.0]


def alone(cohort, params):
    """The same cohort as the only member of its own set, weight ignored."""
    return _cohorts.CohortSet(
        (_cohorts.Cohort(stage=cohort.stage, banked_age=cohort.banked_age, weight=1.0),),
        stage_params=params,
    )


def test_crossings_answer_for_every_cohort_and_not_only_the_first() -> None:
    """The finding, stated directly. Both rows are real and they differ."""
    params = ladder()
    got = to_numpy(
        _engine.crossings(np.asarray(SPREAD), stage_params=params, cohorts=two_cohorts(params))
    )
    assert got.shape == (2, 4), f"expected cohorts x boundaries, got {got.shape}"
    np.testing.assert_array_equal(got[0], [0, 1, 2, 4], "the cohort banked 20 into stage two")
    np.testing.assert_array_equal(got[1], [2, 3, 4, 5], "the fresh cohort")


def test_each_row_is_what_that_cohort_produces_alone() -> None:
    """The property that holds for any ladder and any totals, which is what makes
    it worth more than the worked case above."""
    params = ladder()
    cohorts = two_cohorts(params)
    got = to_numpy(_engine.crossings(np.asarray(SPREAD), stage_params=params, cohorts=cohorts))
    for row, cohort in enumerate(cohorts.cohorts):
        separately = to_numpy(
            _engine.crossings(
                np.asarray(SPREAD), stage_params=params, cohorts=alone(cohort, params)
            )
        )
        np.testing.assert_array_equal(
            got[row], separately[0], f"row {row} disagrees with that cohort computed alone"
        )


def test_the_cohort_axis_is_there_for_one_cohort() -> None:
    """Even for one. The same rule that already gives a single boundary its own
    axis: never let the shape of an answer depend on how many things were asked
    for, because the single-item branch is the one nobody exercises."""
    got = to_numpy(
        _engine.crossings(np.asarray(SPREAD), stage_params=ladder(), cohorts=one_cohort())
    )
    assert got.shape == (1, 4), f"expected one cohort by four boundaries, got {got.shape}"


def test_the_cohort_axis_is_there_when_no_cohorts_were_given() -> None:
    got = to_numpy(_engine.crossings(np.asarray(SPREAD), stage_params=ladder(), cohorts=None))
    assert got.shape == (1, 4), f"expected one cohort by four boundaries, got {got.shape}"


def test_rows_follow_the_order_of_the_cohort_set() -> None:
    """So a caller can zip the rows with the weights. Nothing sorts them."""
    params = ladder()
    forward = two_cohorts(params)
    backward = _cohorts.CohortSet(tuple(reversed(forward.cohorts)), stage_params=params)

    first = to_numpy(_engine.crossings(np.asarray(SPREAD), stage_params=params, cohorts=forward))
    second = to_numpy(_engine.crossings(np.asarray(SPREAD), stage_params=params, cohorts=backward))

    np.testing.assert_array_equal(first[0], second[1])
    np.testing.assert_array_equal(first[1], second[0])


def test_a_grid_keeps_cohorts_and_boundaries_ahead_of_the_cells() -> None:
    totals = np.array([[0.0, 0.0], [130.0, 10.0], [400.0, 20.0]])
    got = to_numpy(_engine.crossings(totals, stage_params=ladder(), cohorts=two_cohorts()))
    assert got.shape == (2, 4, 2), f"expected cohorts x boundaries x cells, got {got.shape}"


def test_a_reserved_value_is_per_cohort_and_does_not_collapse() -> None:
    """One cohort reaches a boundary and another never does. A -1 that spread
    across the rows would be this same bug wearing different clothes."""
    params = ladder()
    got = to_numpy(
        _engine.crossings(np.array([0.0, 130.0]), stage_params=params, cohorts=two_cohorts(params))
    )
    assert got[0, 1] == 1, "the banked cohort passed boundary 150 on day 1"
    assert got[1, 1] == _engine.NEVER_CROSSED, "the fresh one never did"


def test_missing_input_is_unknown_in_every_row() -> None:
    got = to_numpy(
        _engine.crossings(np.array([np.nan, np.nan]), stage_params=ladder(), cohorts=two_cohorts())
    )
    assert (got == _engine.UNKNOWN).all()


def test_twelve_cohorts_give_twelve_rows() -> None:
    """A population spread finely is the case the engine was shaped for."""
    params = ladder()
    spread = _cohorts.CohortSet(
        tuple(
            _cohorts.Cohort(stage=params.stage_names[0], banked_age=float(age), weight=1.0 / 12.0)
            for age in np.linspace(0.0, 90.0, 12)
        ),
        stage_params=params,
    )
    got = to_numpy(_engine.crossings(np.asarray(SPREAD), stage_params=params, cohorts=spread))
    assert got.shape == (12, 4)


def test_event_crossings_answer_for_every_cohort_too() -> None:
    """The identical line is in both functions, and fixing one is how this
    comes back."""
    params = ladder(events=(_params.IntoStage("hatch", stage="first", degree_days=80.0),))
    cohorts = two_cohorts(params)
    got = to_numpy(
        _engine.event_crossings(np.asarray(SPREAD), stage_params=params, cohorts=cohorts)
    )
    assert got.shape == (2, 1), f"expected two cohorts by one event, got {got.shape}"
    for row, cohort in enumerate(cohorts.cohorts):
        separately = to_numpy(
            _engine.event_crossings(
                np.asarray(SPREAD), stage_params=params, cohorts=alone(cohort, params)
            )
        )
        np.testing.assert_array_equal(got[row], separately[0])


@pytest.mark.parametrize("form_name", ["chunked", "labeled_chunked"])
def test_a_chunked_multi_cohort_input_is_never_evaluated(form_name: str) -> None:
    """Stacking the cohort axis must not evaluate the graph."""
    with ComputeSpy() as spy:
        got = _engine.crossings(
            INPUT_FORMS[form_name](np.asarray(SPREAD)),
            stage_params=ladder(),
            cohorts=two_cohorts(),
        )
    assert not spy.evaluated
    assert is_chunked(got)


# ------------------------------- the day a double method cannot describe
#
# A double method reads the following day's minimum, so the last day of a series
# has no successor and its value is missing by construction. cumsum carries that
# to the last cumulative value, and the gap test looked at the whole series -- so
# every double-method run reported "unknown" for every boundary it had not
# reached, and "never crossed" became unreachable for half the supported methods.
#
# The repair is structural rather than observational: the library knows the
# method, so it knows that exactly one day at the end is undescribable, and
# excludes that one day from the gap test. It does not go looking for trailing
# missing values, because a season still in progress ends in missing values too
# and reporting "this stage does not occur here" for one of those is the error
# the three answers exist to prevent.


def double_ladder(events=()):
    accumulation = _params.AccumulationParams(base_temp=10.0, method="double_sine")
    return _params.StageParams(
        stage_requirements=STAGE_REQUIREMENTS,
        stage_names=NAMES,
        accumulation=accumulation,
        derived_against=accumulation.version,
        events=events,
    )


def test_a_boundary_never_reached_under_a_double_method_says_never_crossed() -> None:
    """The finding. The last value is missing because the method cannot describe
    that day, not because the weather record has a hole in it."""
    params = double_ladder()
    got = to_numpy(
        _engine.crossings(
            np.array([10.0, 30.0, 60.0, 90.0, np.nan]),
            stage_params=params,
            cohorts=one_cohort(params=params),
        )
    )
    assert (got == _engine.NEVER_CROSSED).all(), (
        "no boundary was reached and the series is complete apart from the day "
        "the method structurally cannot describe"
    )


def test_a_real_gap_under_a_double_method_is_still_unknown() -> None:
    """The structural exclusion must not swallow genuine missingness. This is the
    test that matters most, because the tempting implementation -- ignore trailing
    missing values -- passes the one above and fails this."""
    params = double_ladder()
    got = to_numpy(
        _engine.crossings(
            np.array([10.0, 30.0, np.nan, np.nan, np.nan]),
            stage_params=params,
            cohorts=one_cohort(params=params),
        )
    )
    assert (got == _engine.UNKNOWN).all()


def test_a_truncated_record_under_a_double_method_is_still_unknown() -> None:
    """A season still in progress ends in missing values too. Only one day at the
    end is structural; a second one is data that is not there."""
    params = double_ladder()
    got = to_numpy(
        _engine.crossings(
            np.array([10.0, 30.0, 60.0, np.nan, np.nan]),
            stage_params=params,
            cohorts=one_cohort(params=params),
        )
    )
    assert (got == _engine.UNKNOWN).all()


def test_a_single_method_treats_a_trailing_missing_value_as_a_gap() -> None:
    """Nothing is structural here, so the same array reads differently. This is
    what shows the repair keys on the method rather than on where NaN happens to
    sit."""
    got = crossings([10.0, 30.0, 60.0, 90.0, np.nan])
    assert (got == _engine.UNKNOWN).all()


def test_a_single_method_with_a_complete_series_still_says_never_crossed() -> None:
    got = crossings([10.0, 30.0, 60.0, 90.0])
    assert (got == _engine.NEVER_CROSSED).all()


def test_a_boundary_that_was_crossed_reports_the_same_day_under_either_method() -> None:
    """The repair touches the never-crossed branch and nothing else."""
    totals = np.array([10.0, 120.0, 200.0, 300.0, np.nan])
    params = double_ladder()
    doubled = to_numpy(
        _engine.crossings(totals, stage_params=params, cohorts=one_cohort(params=params))
    )
    single = crossings(totals)
    assert doubled[0, 0] == 1
    assert single[0] == 1


def test_the_structural_day_does_not_rescue_a_series_that_is_all_missing() -> None:
    """Excluding one day from a two-day series must not leave "never crossed"
    standing on a single unknown value."""
    params = double_ladder()
    got = to_numpy(
        _engine.crossings(
            np.array([np.nan, np.nan]),
            stage_params=params,
            cohorts=one_cohort(params=params),
        )
    )
    assert (got == _engine.UNKNOWN).all()
