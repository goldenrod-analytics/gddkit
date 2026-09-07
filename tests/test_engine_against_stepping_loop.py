"""A day-by-day loop, kept deliberately, to disagree if the fast form drifts.

**This is a design decision rather than a test detail.** It means maintaining a
second implementation of the same arithmetic on purpose, which the one-engine
rule otherwise forbids. The exemption is that it is never shipped, never called
by anything but these tests, and its whole job is to fail when the vectorised
form stops agreeing with the literal reading of the requirements.

**Both implementations are ours.** This can show they agree. It can never show
that either is right. What establishes correctness is the cited fixtures for the
daily methods, and nothing here substitutes for them.
"""

from __future__ import annotations

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from conftest import to_numpy
from gddkit import _cohorts, _engine, _params


def build(requirements):
    accumulation = _params.AccumulationParams(base_temp=10.0, method="single_sine")
    names = tuple(f"stage-{index}" for index in range(len(requirements) + 1))
    return _params.StageParams(
        stage_requirements=tuple(requirements),
        stage_names=names,
        accumulation=accumulation,
        derived_against=accumulation.version,
    )


def stepping_loop(totals, boundaries, offset):
    """The literal reading: walk the days, and count boundaries as they pass.

    Deliberately naive. It moves the data rather than the boundaries, which is
    the spelling the engine avoids for memory -- and the one whose rounding
    differs, which is exactly what makes the comparison worth running.
    """
    out = []
    for total in totals:
        if np.isnan(total):
            out.append(_engine.UNKNOWN)
            continue
        position = offset + total
        count = 0
        for boundary in boundaries:
            if position >= boundary:
                count += 1
        out.append(count)
    return out


@given(
    daily=st.lists(
        st.floats(0.0, 40.0, allow_nan=False, allow_infinity=False, allow_subnormal=False),
        min_size=1,
        max_size=60,
    ),
    requirements=st.lists(
        st.floats(1.0, 200.0, allow_nan=False, allow_infinity=False, allow_subnormal=False),
        min_size=1,
        max_size=6,
    ),
    banked=st.floats(0.0, 0.99, allow_nan=False, allow_infinity=False, allow_subnormal=False),
)
@settings(max_examples=2000, deadline=None)
def test_the_engine_agrees_with_the_stepping_loop(daily, requirements, banked) -> None:
    params = build(requirements)
    banked_age = banked * requirements[0]
    cohorts = _cohorts.CohortSet(
        (_cohorts.Cohort(stage=params.stage_names[0], banked_age=banked_age, weight=1.0),),
        stage_params=params,
    )
    totals = np.cumsum(np.asarray(daily, dtype=float))

    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        got = to_numpy(_engine.stage_index(totals, stage_params=params, cohorts=cohorts))
        expected = stepping_loop(totals, params.boundaries, banked_age)

    assert list(got) == expected


@given(
    boundary=st.floats(1.0, 500.0, allow_nan=False, allow_infinity=False, allow_subnormal=False),
    offset=st.floats(0.0, 400.0, allow_nan=False, allow_infinity=False, allow_subnormal=False),
    steps=st.integers(-3, 3),
)
@settings(max_examples=3000, deadline=None)
def test_they_agree_within_a_few_units_in_the_last_place_of_a_boundary(
    boundary: float, offset: float, steps: int
) -> None:
    """Totals placed either side of a landing rather than exactly on one.

    An earlier experiment generated the total as `boundary - offset` and then
    compared it against `boundary - offset`, so one side of the comparison was
    guaranteed and it passed for the wrong reason. Nudging by a few units in the
    last place is what makes the two spellings disagree at all: `offset + total`
    and `total >= boundary - offset` round at different points, in both
    directions.

    The library's promise is that a crossing may fall one day either side of
    where infinite precision would put it. Anything larger is a real
    disagreement.
    """
    exact = boundary - offset
    total = exact
    for _ in range(abs(steps)):
        total = np.nextafter(total, np.inf if steps > 0 else -np.inf)
    if total < 0:
        return

    params = build([boundary])
    cohorts = _cohorts.CohortSet(
        (
            _cohorts.Cohort(
                stage=params.stage_names[0], banked_age=min(offset, boundary * 0.999), weight=1.0
            ),
        ),
        stage_params=params,
    )
    banked_age = cohorts.cohorts[0].banked_age
    totals = np.array([total], dtype=float)

    got = int(to_numpy(_engine.stage_index(totals, stage_params=params, cohorts=cohorts))[0])
    expected = stepping_loop(totals, params.boundaries, banked_age)[0]

    assert abs(got - expected) <= 1, (
        "the two spellings may differ by one boundary at a landing, and no more"
    )


def test_the_loop_and_the_engine_treat_a_missing_value_the_same() -> None:
    params = build([100.0, 50.0])
    cohorts = _cohorts.CohortSet(
        (_cohorts.Cohort(stage=params.stage_names[0], banked_age=0.0, weight=1.0),),
        stage_params=params,
    )
    totals = np.array([0.0, np.nan, 200.0])
    got = list(to_numpy(_engine.stage_index(totals, stage_params=params, cohorts=cohorts)))
    assert got == stepping_loop(totals, params.boundaries, 0.0)
