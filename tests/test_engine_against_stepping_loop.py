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

    # Exact equality is stronger than the library promises, and asserting it
    # failed on an example Hypothesis found on 2026-09-07: offset 1/3, total 2/3,
    # boundary 1.0. `offset + total` rounds up to exactly 1.0 and counts a
    # crossing; `total >= boundary - offset` does not. The true sum of those two
    # doubles is below 1.0, so the engine is the more accurate of the two here.
    #
    # So the promise is asserted instead, in two halves: they may differ by one
    # boundary, and only where a total sits within a few units in the last place
    # of one. The second half is what keeps this from being a licence to disagree
    # anywhere.
    for day, (mine, theirs) in enumerate(zip(got, expected, strict=True)):
        if mine == theirs:
            continue
        assert abs(mine - theirs) <= 1, (
            f"day {day}: the engine says {mine} and the loop says {theirs}. The two "
            f"spellings may differ by one boundary at a landing, and no more."
        )
        position = banked_age + float(totals[day])
        gap, boundary = min((abs(position - b), b) for b in params.boundaries)
        scale = max(abs(position), abs(boundary), 1.0)
        assert gap <= 4 * np.spacing(scale), (
            f"day {day}: the engine says {mine} and the loop says {theirs}, but the "
            f"total sits {gap:g} from the nearest boundary ({boundary:g}), which is "
            f"{gap / np.spacing(scale):.1f} units in the last place away. A "
            f"disagreement that far from a landing is a real one."
        )


@given(
    requirements=st.lists(
        st.floats(1.0, 200.0, allow_nan=False, allow_infinity=False, allow_subnormal=False),
        min_size=1,
        max_size=6,
    ),
    banked=st.floats(0.0, 0.99, allow_nan=False, allow_infinity=False, allow_subnormal=False),
    which=st.integers(0, 5),
    steps=st.integers(-3, 3),
)
@settings(max_examples=3000, deadline=None)
def test_a_total_landing_on_a_boundary_counts_that_boundary_or_the_one_before(
    requirements: list[float], banked: float, which: int, steps: int
) -> None:
    """Totals placed either side of a landing rather than exactly on one.

    **This test used to build a single boundary, and that made it unfalsifiable.**
    With one boundary both the engine and the loop can only answer 0 or 1, so
    `abs(got - expected) <= 1` was true of every possible pair of answers.
    Replacing the whole crossing comparison with "nothing ever crosses, ever"
    left it passing. Found by mutation on 2026-09-07.

    Several boundaries fix that, and let the answer be pinned rather than merely
    bounded: with the total landing on boundary `index`, every earlier boundary is
    certainly passed and every later one certainly is not, so the count is
    `index` or `index + 1` and nothing else. That is a statement a broken engine
    fails.

    The banked age is also the offset the total is built from, which it was not
    before -- the old version clamped the offset to `boundary * 0.999` after using
    the unclamped value to place the total, so a large share of generated examples
    were not near a landing at all.
    """
    params = build(requirements)
    boundaries = params.boundaries
    index = which % len(boundaries)

    banked_age = banked * requirements[0]
    cohorts = _cohorts.CohortSet(
        (_cohorts.Cohort(stage=params.stage_names[0], banked_age=banked_age, weight=1.0),),
        stage_params=params,
    )

    total = boundaries[index] - banked_age
    for _ in range(abs(steps)):
        total = np.nextafter(total, np.inf if steps > 0 else -np.inf)
    totals = np.array([total], dtype=float)

    got = int(to_numpy(_engine.stage_index(totals, stage_params=params, cohorts=cohorts))[0])
    expected = stepping_loop(totals, boundaries, banked_age)[0]

    assert got in (index, index + 1), (
        f"a total landing on boundary {index} ({boundaries[index]:g}) must count "
        f"{index} or {index + 1} boundaries passed, not {got}. Boundaries: "
        f"{[f'{b:g}' for b in boundaries]}, offset {banked_age:g}."
    )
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
