"""Accumulation, the stage ladder, cohorts and crossings.

**Development is one running total, and a cohort is a constant added to it.**
Every stage shares one base temperature, so one accumulator serves the whole
ladder and a stage is a range on one number rather than something to track. A
cohort that overwintered partly developed starts partway along, and both it and a
fresh one advance by the same amount each day because they are in the same cell
feeling the same weather.

Three things follow, and they are why this shape was chosen. Carrying a remainder
across a transition is the representation rather than code, since nothing is ever
subtracted and so nothing can be discarded. One cohort and fifty run the same
code, because the general case is a weighted sum and the simple case is that sum
with one term. And the whole thing stays array-generic, because comparison,
addition and summation are universal functions.

**Internally the boundaries move, not the data.** Asking whether ``offset +
total`` has passed a boundary is nearly the same question as asking whether
``total`` has passed ``boundary - offset``, and the second never copies the
cumulative_gdd array. Nearly, not exactly: the two spellings round at different
points, so they disagree for totals within a few units in the last place of a
boundary, in both directions. The library promises a crossing may fall one day
either side of where infinite precision would put it, and sets no tolerance --
any value would be a numerical artifact dressed as a biological threshold.
"""

from __future__ import annotations

import warnings
from typing import Any, Final

import numpy as np

from . import _kernels
from ._biofix import FIRST_DAY
from ._cohorts import CohortSet
from ._errors import (
    BiofixNotSupplied,
    CallError,
    StageAdvanceWarning,
    TimeAxisError,
    UncheckedTimeAxisWarning,
)
from ._params import AccumulationParams, StageParams

__all__ = [
    "NEVER_CROSSED",
    "UNKNOWN",
    "accumulate",
    "crossings",
    "event_crossings",
    "stage_distribution",
    "stage_index",
]

#: A boundary this cell never reached. Distinct from December, and from the final
#: day of the season -- "this stage does not occur here this year" is not "it
#: occurs late", and a rule firing on the second is wrong.
NEVER_CROSSED: Final = -1

#: No answer: the input was absent. Used by every output that reserves a value,
#: so a caller reading a stage index beside a crossing time does not meet -1
#: meaning two different things.
UNKNOWN: Final = -2

_TIME_AXIS: Final = 0


def _is_labelled(array: Any) -> bool:
    return type(array).__module__.startswith("xarray")


def _is_lazy(array: Any) -> bool:
    """True for a dask array, or a labelled array wrapping one.

    Note that ``getattr(array, "data", array)`` does not work here: a numpy array
    has a ``.data`` attribute and it is a memoryview, so the obvious spelling
    reports every plain array as something other than plain.
    """
    underlying = array.data if _is_labelled(array) else array
    return type(underlying).__module__.startswith("dask")


def accumulate(
    daily: Any,
    *,
    accumulation: AccumulationParams,
    start: Any = None,
) -> Any:
    """Sum degree days along time, beginning where the season was anchored.

    ``start`` slices, so the result begins at the biofix and the earlier days are
    absent from the answer. That is the correct reading rather than a
    convenience: a day before the season was anchored is not a day on which no
    heat accumulated, it is a day the model does not describe.

    The numbers are identical to the caller slicing the array first. What this
    adds is the guard below -- a caller who forgets to resolve a biofix otherwise
    accumulates from whatever day their array happens to begin, and that is a
    wrong answer with nothing about it to notice.
    """
    if not _is_labelled(daily):
        # The labelled path refuses a time axis that is not consecutive daily
        # dates. This one carries no dates, so the same input cannot be told
        # apart from a correct one, and the guarantee moves to the caller.
        warnings.warn(
            "this input carries no dates, so its time axis was not checked. "
            "Accumulation assumes the first axis is time, and that its values are "
            "consecutive daily ones, in order, with none skipped or duplicated. "
            "An array laid out (cell, time) accumulates across cells instead, and "
            "nothing in a plain array can reveal that -- a skipped week likewise "
            "accumulates as though the days ran on. Pass a labelled array, whose "
            "time dimension is found by name, to have both checked.",
            UncheckedTimeAxisWarning,
            stacklevel=2,
        )

    length = daily.shape[_TIME_AXIS] if daily.ndim else 1

    if start is None:
        if accumulation.biofix is not None:
            raise BiofixNotSupplied(
                "these accumulation parameters carry a biofix rule, so accumulation "
                "has to be told where the season starts. Resolve the rule and pass "
                "the position as `start`, or pass FIRST_DAY to accumulate the whole "
                "input deliberately. Omitting it would accumulate from whatever day "
                "the array happens to begin, which is a wrong answer with nothing "
                "about it to notice."
            )
        offset = 0
    elif start is FIRST_DAY:
        offset = 0
    else:
        offset = int(start)
        if not 0 <= offset < length:
            raise TimeAxisError(
                f"start position {offset} is outside the input, which has {length} days"
            )

    sliced = daily[offset:] if offset else daily
    doubled = sliced.astype(np.float64)

    # Accumulate in double precision even from single, because a chunked scan
    # sums in a different order and single precision would let chunk layout
    # change the answer -- and a rechunk is not even a change to this library.
    if _is_labelled(doubled):
        # The labelled default skips missing values, which treats a missing day
        # as zero. That would choose a gap policy for the caller through a
        # keyword nobody wrote, and give the two paths different answers.
        return doubled.cumsum(dim=doubled.dims[_TIME_AXIS], skipna=False)
    return doubled.cumsum(axis=_TIME_AXIS)


def positions(stage_params: StageParams, cohorts: CohortSet | None) -> tuple[float, ...]:
    if cohorts is None:
        return (0.0,)
    return cohorts.offsets


def weights(cohorts: CohortSet | None) -> tuple[float, ...]:
    if cohorts is None:
        return (1.0,)
    return cohorts.weights


def _count_passed(cumulative_gdd: Any, targets: tuple[float, ...], offset: float) -> Any:
    """How many of ``targets`` this total has reached, as a float.

    The boundaries move rather than the data: ``total >= boundary - offset``
    never copies the cumulative_gdd array, where ``offset + total`` allocates one
    copy per cohort, which at production extent is a memory fault rather than an
    inefficiency.
    """
    counted = None
    for target in targets:
        passed = (cumulative_gdd >= (target - offset)) * 1.0
        counted = passed if counted is None else counted + passed
    return counted if counted is not None else cumulative_gdd * 0.0


def _known(cumulative_gdd: Any) -> Any:
    """1.0 where the total is a real number, 0.0 where it is absent.

    A comparison rather than an ``isnan`` call, so it composes the same way on
    every input type. ``x == x`` is false exactly at a missing value.
    """
    return (cumulative_gdd == cumulative_gdd) * 1.0


def stage_index(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
) -> Any:
    """Which stage a cell is in, densely over time.

    Meaningful for one cohort. A population spread over several has no single
    stage, and inventing an average of a category would be worse than refusing.

    **The missing-value repair is the subtle part.** A missing total compares
    false against every boundary, and reversing the comparison does not help:
    ``missing >= 150`` is false and so is ``missing < 150``. For a real number
    exactly one of those is true, so a false here means "no answer" rather than
    "below the boundary". Counting therefore returns zero -- a perfectly valid
    stage index -- and a masked cell would arrive as the first life stage,
    confidently.

    So the count is multiplied by whether the cell is known, and the reserved
    value added back where it is not. That is arithmetic and comparison only;
    ``np.where`` would do the same job and is excluded.
    """
    offsets = positions(stage_params, cohorts)
    if len(offsets) > 1:
        raise CallError(
            f"a dense stage index is meaningful for one cohort, and {len(offsets)} "
            f"were supplied. A population spread across several stages has no single "
            f"index; ask for the weighted stage distribution instead."
        )

    counted = _count_passed(cumulative_gdd, stage_params.boundaries, offsets[0])
    known = _known(cumulative_gdd)
    _warn_if_a_cohort_clears_several_stages(counted, stage_params)

    repaired = counted * known + UNKNOWN * (1.0 - known)
    return repaired.astype(np.int64)


def stage_distribution(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
) -> Any:
    """The fraction of the population in each stage.

    The useful answer for a scout is not "egg hatch on March 12" but "roughly
    this fraction is in the first two instars now" -- the first sentence is a poor
    summary of what a mixed-age population does in a field.

    Returned with a stage axis last, so a caller indexes it by the ladder's names.
    """
    boundaries = stage_params.boundaries
    offsets = positions(stage_params, cohorts)
    shares = weights(cohorts)

    # Counted once per cohort rather than once per cohort per stage. The
    # inner call did not depend on the stage, so the work was stages times
    # larger than the docstring and the guide both promise -- 60 passes for
    # twelve cohorts and four boundaries where twelve will do.
    counted_by_cohort = [_count_passed(cumulative_gdd, boundaries, offset) for offset in offsets]

    planes = []
    for stage in range(len(boundaries) + 1):
        share = None
        for counted, weight in zip(counted_by_cohort, shares, strict=True):
            here = (counted == stage) * weight
            share = here if share is None else share + here
        # `share * known` sends an absent cell to zero, which is a number a
        # caller will believe -- and on a gridded product it is the ordinary
        # state of every cell outside the domain, so "do the weights sum to one"
        # answers False for the sea. Adding `total - total` is zero wherever the
        # total is real and missing wherever it is not, which is the idiom the
        # stage index already uses for the same repair.
        planes.append(share + (cumulative_gdd - cumulative_gdd))

    return _stack_last(planes, cumulative_gdd, names=stage_params.stage_names)


def _warn_if_a_cohort_clears_several_stages(counted: Any, stage_params: StageParams) -> None:
    """Report what was observed, and name no cause.

    A short stage and a hot day can do this honestly; whether it is wrong depends
    on how finely the caller divided their species' development, which is their
    business. What it indicates is a ladder finer than the daily resolution of
    the weather -- but saying so would be an inference, and the inference was
    wrong the first time somebody made it next door.
    """
    # Detecting this means reading the values, and reading a chunked array
    # evaluates it -- which would cost the laziness the whole engine is arranged
    # around, to raise a warning the caller may not even want. The design assumed
    # detection was free ("one difference along time and a comparison"); on a
    # lazy array it is not. So the check runs where the data is already in
    # memory and is skipped where it is not, and this comment is the record that
    # the warning is therefore not raised for every input.
    if _is_lazy(counted):
        return

    values = np.asarray(counted.values if _is_labelled(counted) else counted, dtype=float)
    if values.ndim == 0 or values.shape[_TIME_AXIS] < 2:
        return
    steps = np.diff(values, axis=_TIME_AXIS)
    finite = steps[np.isfinite(steps)]
    if finite.size == 0:
        return
    largest = int(np.nanmax(finite))
    if largest > 1:
        warnings.warn(
            f"a cohort cleared {largest} stages between two consecutive days. The "
            f"shortest requirement in this ladder is "
            f"{min(stage_params.stage_requirements):g} degree days.",
            StageAdvanceWarning,
            stacklevel=3,
        )


def _structural_tail(stage_params: StageParams) -> int:
    """Days at the end of a series the method cannot describe.

    A double-curve method reads the following day's minimum, so the last day of
    any series has no successor and its value is missing by construction. That
    is not a hole in the weather record, and treating it as one made "never
    crossed" unreachable for every double-method run -- the answer became
    "unknown" for every boundary a cell had not reached.

    **Structural rather than observational, deliberately.** The tempting version
    ignores a trailing run of missing values, which also passes the obvious test.
    But a season still in progress ends in missing values too, and reporting
    "this stage does not occur here" for one of those is exactly the error the
    three answers exist to prevent. The library knows the method, so it knows
    that precisely one day is undescribable, and excludes that one.
    """
    return 1 if stage_params.accumulation.method in _kernels.DOUBLE_METHODS else 0


def _describable(cumulative_gdd: Any, structural_tail: int) -> Any:
    """The stretch of the series a gap could honestly hide in."""
    if not structural_tail or not cumulative_gdd.ndim:
        return cumulative_gdd
    if cumulative_gdd.shape[_TIME_AXIS] <= structural_tail:
        # Nothing would be left to judge, so the whole series stands and a total
        # that is missing throughout stays unknown rather than never crossed.
        return cumulative_gdd
    return cumulative_gdd[:-structural_tail]


def _crossing_day(
    cumulative_gdd: Any, target: float, offset: float, structural_tail: int = 0
) -> Any:
    """The first day this total reached ``target``, or a reserved value.

    Three answers, so two reserved values. A day count cannot be negative, so
    neither reuses anything the data could produce, and the final day never
    stands in for anything.
    """
    passed = cumulative_gdd >= (target - offset)
    day = (
        passed.argmax(axis=_TIME_AXIS)
        if not _is_labelled(passed)
        else passed.argmax(dim=passed.dims[_TIME_AXIS])
    )
    ever = _reduce_any(passed)
    describable = _describable(cumulative_gdd, structural_tail)
    hole = _reduce_any(describable != describable)

    # crossed -> the day; not crossed and no hole -> never; not crossed with a
    # hole -> unknown, because it may have crossed inside the gap.
    return (
        day * ever + NEVER_CROSSED * (1 - ever) * (1 - hole) + UNKNOWN * (1 - ever) * hole
    ).astype(np.int64)


def _reduce_any(mask: Any) -> Any:
    if _is_labelled(mask):
        return mask.any(dim=mask.dims[_TIME_AXIS]) * 1
    return mask.any(axis=_TIME_AXIS) * 1


def crossings(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
) -> Any:
    """The first day each stage boundary was passed.

    Stage boundaries are ordered and complete: they partition the axis, every
    position falls in exactly one stage, and the crossings are monotone. So
    differencing consecutive ones gives how long each stage lasted, and that is
    always valid -- which is exactly what is not true of events.

    The output carries a cohort axis and a boundary axis, both of them even at
    length one, because a shape that depends on how many things were requested
    puts the single-item case in the branch nobody exercises.

    **Every cohort is answered, and that is the whole point.** This used to read
    ``positions(...)[0]`` and report for the first cohort alone. That line is
    correct in :func:`stage_index`, where a refusal runs ahead of it and
    guarantees there is only one; copied here with nothing ahead of it, it meant
    "first" rather than "only" and silently discarded the rest of the population.
    """
    offsets = positions(stage_params, cohorts)
    tail = _structural_tail(stage_params)
    return _stack_first(
        [
            _stack_first(
                [
                    _crossing_day(cumulative_gdd, boundary, offset, tail)
                    for boundary in stage_params.boundaries
                ],
                cumulative_gdd,
                dim="boundary",
            )
            for offset in offsets
        ],
        cumulative_gdd,
        dim="cohort",
    )


def event_crossings(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
) -> Any:
    """The first day each event was passed.

    The same reduction over a different list of named positions -- a stage
    boundary and an event are the same thing to the code that finds them. They
    are separate outputs because the two carry different guarantees: events are
    neither ordered nor complete, several can sit inside one stage, and
    differencing a merged axis would look like stage durations and would not be.
    """
    offsets = positions(stage_params, cohorts)
    tail = _structural_tail(stage_params)
    targets = [
        stage_params.boundary_before(event.stage) + event.offset for event in stage_params.events
    ]
    return _stack_first(
        [
            _stack_first(
                [_crossing_day(cumulative_gdd, target, offset, tail) for target in targets],
                cumulative_gdd,
                dim="event",
            )
            for offset in offsets
        ],
        cumulative_gdd,
        dim="cohort",
    )


# ---------------------------------------------------------------------------
# Assembling an axis the input did not have.
#
# This is structure rather than arithmetic, and it is the one place the engine
# has to know what it was given: stacking is not a universal function and there
# is no spelling of it that serves all three types. The arithmetic above stays
# branch-free; only the assembly below dispatches, and naming the new dimension
# is the labelled layer's job.


def _to_plain(array: Any) -> Any:
    if hasattr(array, "compute"):
        array = array.compute()
    if hasattr(array, "values"):
        array = array.values
    return array


def _empty_axis(like: Any, dim: str) -> Any:
    """A zero-length axis, in the type the caller handed in.

    This used to return a bare numpy array whatever it was given, so
    `event_crossings` on a labelled input with no events -- the default,
    since events are optional -- came back as something the labelled layer
    then asked for `.dims`, raising an untyped `AttributeError`. It also
    called `.compute()` to learn a shape that was already known, which
    would evaluate a chunked graph to build an array holding nothing.
    """
    shape = (0,) + tuple(like.shape[1:])
    if _is_lazy(like):
        import dask.array

        values: Any = dask.array.zeros(shape, dtype=np.int64)
    else:
        values = np.zeros(shape, dtype=np.int64)
    if not _is_labelled(like):
        return values

    import xarray

    dims = (dim, *like.dims[1:])
    coords = {name: like.coords[name] for name in like.dims[1:] if name in like.coords}
    return xarray.DataArray(values, dims=dims, coords=coords)


def _stack_first(planes: list[Any], like: Any, *, dim: str) -> Any:
    if not planes:
        return _empty_axis(like, dim)
    if _is_labelled(planes[0]):
        import xarray

        return xarray.concat(planes, dim=dim)
    if type(planes[0]).__module__.startswith("dask"):
        import dask.array

        return dask.array.stack(planes, axis=0)  # type: ignore[no-untyped-call]
    return np.stack(planes, axis=0)


def _stack_last(planes: list[Any], like: Any, *, names: tuple[str, ...] = ()) -> Any:
    if _is_labelled(planes[0]):
        import xarray

        stacked = xarray.concat(planes, dim="stage").transpose(..., "stage")
        if names:
            # The fractions are meaningless without the names, and a bare
            # integer axis makes the caller keep the ladder beside the
            # array. The design said this from the start; only the
            # attribute was ever written.
            stacked = stacked.assign_coords(stage=list(names))
        return stacked
    if type(planes[0]).__module__.startswith("dask"):
        import dask.array

        return dask.array.stack(planes, axis=-1)  # type: ignore[no-untyped-call]
    return np.stack(planes, axis=-1)
