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
    params = params or ladder()
    return to_numpy(
        _engine.crossings(
            np.asarray(totals, dtype=float),
            stage_params=params,
            cohorts=cohorts or one_cohort(params=params),
        )
    )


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
    assert got.shape == (4, 2), f"expected boundaries x cells, got {got.shape}"
    assert got[0, 0] == 1
    assert got[0, 1] == _engine.NEVER_CROSSED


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
    assert got.shape == (1,)
    assert got[0] == 2


def test_both_outputs_exist_even_when_no_events_are_defined() -> None:
    """An empty axis rather than a missing output. A shape that depends on how
    many things were asked for is the thing already refused above."""
    got = to_numpy(
        _engine.event_crossings(np.array([0.0, 400.0]), stage_params=ladder(), cohorts=one_cohort())
    )
    assert got.shape == (0,)


def test_events_are_not_merged_into_the_boundary_axis() -> None:
    """Differencing a merged axis would look like stage durations and would not
    be -- an invariant that stopped being a property of the array and became a
    property of a subset the array does not mark."""
    params = ladder(events=(_params.IntoStage("hatch", stage="first", degree_days=80.0),))
    cohorts = one_cohort(params=params)
    totals = np.array([0.0, 90.0, 400.0])
    stages = to_numpy(_engine.crossings(totals, stage_params=params, cohorts=cohorts))
    events = to_numpy(_engine.event_crossings(totals, stage_params=params, cohorts=cohorts))
    assert len(stages) == len(STAGE_REQUIREMENTS)
    assert len(events) == 1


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

    assert by_event[0] == by_boundary[0], "the event and the boundary name the same day"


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
