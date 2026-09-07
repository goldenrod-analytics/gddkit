"""The public functions, and the routing that decides which path an input takes.

**One function per job, with no unchecked variant beside it.** The tempting extra
is a second entry point for callers who have plain arrays and no labels to
validate. It would accept a labelled array too, because the arithmetic
underneath does not care what it is given, and it would return the right shape
and the right dtype -- having checked no units, since that check lives only on
the labelled path, and constructed no metadata, so the answer would inherit
``units: "degC"`` and claim to be a temperature. A wrong number that looks
entirely correct, found when somebody questions a predicted date rather than
when the call was made.

So there is one function per job and it routes on what it was given. A caller who
wants the arithmetic without the checks reaches into the private modules and owns
the consequences.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from . import _engine, _kernels, _labeled
from ._biofix import BiofixRule
from ._cohorts import CohortSet
from ._errors import MixedInputTypes
from ._params import AccumulationParams, StageParams

__all__ = [
    "accumulate",
    "crossings",
    "daily_gdd",
    "event_crossings",
    "phenology",
    "resolve_biofix",
    "stage_distribution",
    "stage_index",
]


def _labelled(array: Any) -> bool:
    return type(array).__module__.startswith("xarray")


def _require_one_kind(*arrays: Any) -> bool:
    """True when the inputs are labelled, raising when they are not all alike."""
    kinds = {_labelled(array) for array in arrays if array is not None}
    if len(kinds) > 1:
        raise MixedInputTypes(
            "one plain array and one labelled array were given. That is a caller "
            "error rather than something to coerce: the labelled one carries units "
            "and dates that the plain one does not, and silently dropping them "
            "would skip the checks that make the answer trustworthy."
        )
    return kinds.pop() if kinds else False


def _time_first(array: Any) -> Any:
    """Put time at position 0, so every layer below can assume it is there.

    The arithmetic and the engine identify the time axis positionally, and that
    is a reasonable thing for them to do -- they run on plain arrays too, where
    there is nothing else to go on. What was wrong was leaving the assumption
    unmet: a labelled grid held as ``(y, x, time)`` reached them with ``y`` in
    the position they read as time.

    So the labelled layer settles it once, here, by name. Transposing is lazy,
    so a chunked input is not evaluated, and the output's dimension order is
    then the same whichever way the caller held their data.
    """
    dim = _labeled.time_dim(array)
    if array.dims[0] == dim:
        return array
    return array.transpose(dim, ...)


def _prepare(*arrays: Any) -> tuple[bool, _labeled.Contract | None, tuple[Any, ...]]:
    """Route, and on the labelled path read the contract, check the axis, and
    put time first."""
    is_labelled = _require_one_kind(*arrays)
    if not is_labelled:
        return False, None, arrays
    present = [array for array in arrays if array is not None]
    contract = _labeled.read_contract(*present)
    for array in present:
        _labeled.check_time_axis(array)
    ordered = tuple(None if array is None else _time_first(array) for array in arrays)
    return True, contract, ordered


def _has_time_coord(array: Any) -> bool:
    return _labeled.TIME_NAME in getattr(array, "dims", ()) and (_labeled.TIME_NAME in array.coords)


def _time_span(array: Any) -> tuple[str, int]:
    dates = np.asarray(array.coords[_labeled.TIME_NAME].values).astype("datetime64[D]")
    return f"{dates[0]}/{dates[-1]}", int(dates.size)


def _finish(
    result: Any,
    *,
    sources: list[Any],
    contract: _labeled.Contract,
    described: dict[str, Any],
    carry_attrs: list[str] | None,
    input_id: str | None,
) -> Any:
    """Attach constructed metadata, then whatever the caller asked to carry."""
    # From the result rather than the input: `start` slices, so an accumulated
    # array covers fewer days than the temperatures it came from, and reporting
    # the input's span would claim days the answer does not describe.
    spanned = result if _has_time_coord(result) else sources[0]
    span, count = _time_span(spanned)
    merged: dict[str, Any] = {}
    for source in sources:
        merged.update(source.attrs)

    attrs = dict(described)
    attrs.update(
        _labeled.common_attrs(
            day_definition=contract.day_definition,
            input_id=input_id,
            time_span=span,
            day_count=count,
        )
    )
    attrs.update(_labeled.carried(merged, carry_attrs))

    out = result.copy()
    out.attrs = attrs
    return out


def daily_gdd(
    tmin: Any,
    tmax: Any,
    *,
    accumulation: AccumulationParams,
    tmin_next: Any = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """One day's degree days, for every day given.

    ``tmin_next`` is the following day's minimum, which only the double-curve
    methods read. For them it is required: substituting the day's own minimum
    would compute the single-curve method and report it under the double one's
    name. The last day of a series has no successor and gets a missing value.
    """
    is_labelled, contract, (tmin, tmax, tmin_next) = _prepare(tmin, tmax, tmin_next)

    result = _kernels.daily(
        tmin,
        tmax,
        method=accumulation.method,
        base=accumulation.base_temp,
        upper=accumulation.upper_temp,
        cutoff=accumulation.cutoff,
        tmin_next=tmin_next,
    )
    if not is_labelled:
        return result

    assert contract is not None
    sources = [array for array in (tmin, tmax) if array is not None]
    return _finish(
        result,
        sources=sources,
        contract=contract,
        described=_labeled.daily_attrs(units=contract.units, accumulation=accumulation),
        carry_attrs=carry_attrs,
        input_id=input_id,
    )


def accumulate(
    daily: Any,
    *,
    accumulation: AccumulationParams,
    start: Any = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """Sum degree days along time, beginning where the season was anchored.

    ``start`` slices, so the result begins at the biofix and the earlier days are
    absent from the answer rather than zero. Pass :data:`FIRST_DAY` to mean the
    whole input deliberately; omitting the argument when the parameters carry a
    biofix rule is refused, because that would accumulate from whatever day the
    array happens to begin.
    """
    is_labelled, contract, (daily,) = _prepare(daily)
    result = _engine.accumulate(daily, accumulation=accumulation, start=start)
    if not is_labelled:
        return result

    assert contract is not None
    return _finish(
        result,
        sources=[daily],
        contract=contract,
        described=_labeled.accumulated_attrs(
            # The input is already degree days, so its units pass through rather
            # than being derived a second time. The thresholds' units come from
            # what daily_gdd stamped, falling back to the input's own units for
            # an array this library did not produce.
            degree_day_units=contract.units,
            threshold_units=daily.attrs.get("threshold_units", contract.units),
            accumulation=accumulation,
            start=start,
        ),
        carry_attrs=carry_attrs,
        input_id=input_id,
    )


def _staged(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None,
    carry_attrs: list[str] | None,
    input_id: str | None,
    compute: Any,
    described: dict[str, Any],
) -> Any:
    is_labelled, contract, (cumulative_gdd,) = _prepare(cumulative_gdd)
    result = compute(cumulative_gdd)
    if not is_labelled:
        return result

    assert contract is not None
    return _finish(
        result,
        sources=[cumulative_gdd],
        contract=contract,
        described=described,
        carry_attrs=carry_attrs,
        input_id=input_id,
    )


def stage_index(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """Which stage a cell is in, one value per day.

    Meaningful for a single cohort. A population spread over several has no one
    stage, and :func:`stage_distribution` is the answer for that case.
    """
    return _staged(
        cumulative_gdd,
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=carry_attrs,
        input_id=input_id,
        compute=lambda values: _engine.stage_index(
            values, stage_params=stage_params, cohorts=cohorts
        ),
        described=_labeled.stage_index_attrs(stage_names=stage_params.stage_names),
    )


def stage_distribution(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """What fraction of the population is in each stage, one row per day.

    Held densely over the whole time axis this is expensive -- a season of stage
    planes over a continental grid is several gigabytes against a much smaller
    input -- so slice the cumulative array to the days you want before calling.
    """
    return _staged(
        cumulative_gdd,
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=carry_attrs,
        input_id=input_id,
        compute=lambda values: _engine.stage_distribution(
            values, stage_params=stage_params, cohorts=cohorts
        ),
        described=_labeled.distribution_attrs(stage_names=stage_params.stage_names),
    )


def crossings(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """The first day each stage boundary was passed, in days since accumulation
    started.

    **Counted from the start rather than numbered**, so 0 is the first day and 3
    is the fourth. Add the count to the accumulation start date to get a calendar
    date. This was previously described as an ordinal, which reads as "the fourth
    day" and is off by one from what the value holds -- a misreading that actually
    happened, in review, by someone who knew the design.

    The output carries a cohort axis first, then a boundary axis, both present
    even at length one. Stage boundaries are ordered and complete, so
    differencing consecutive crossings within a row gives how long each stage
    lasted. Two values are reserved: -1 for a boundary never reached, and -2 for
    a cell whose input was absent. A count cannot be negative, so neither reuses
    anything the data could produce.
    """
    return _staged(
        cumulative_gdd,
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=carry_attrs,
        input_id=input_id,
        compute=lambda values: _engine.crossings(
            values, stage_params=stage_params, cohorts=cohorts
        ),
        described=_labeled.crossing_attrs(
            names=stage_params.stage_names[:-1],
            cohort_offsets=_engine.positions(stage_params, cohorts),
            cohort_weights=_engine.weights(cohorts),
        ),
    )


def event_crossings(
    cumulative_gdd: Any,
    *,
    stage_params: StageParams,
    cohorts: CohortSet | None = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """The first day each event was passed, in days since accumulation started.

    A separate answer from :func:`crossings` rather than a separate computation.
    Events are neither ordered nor complete -- several can sit inside one stage --
    so differencing a merged axis would look like stage durations and would not
    be. The output exists with an empty axis when no events are defined.
    """
    return _staged(
        cumulative_gdd,
        stage_params=stage_params,
        cohorts=cohorts,
        carry_attrs=carry_attrs,
        input_id=input_id,
        compute=lambda values: _engine.event_crossings(
            values, stage_params=stage_params, cohorts=cohorts
        ),
        described=_labeled.crossing_attrs(
            names=tuple(event.name for event in stage_params.events),
            anchored_in=tuple(event.stage for event in stage_params.events),
            cohort_offsets=_engine.positions(stage_params, cohorts),
            cohort_weights=_engine.weights(cohorts),
        ),
    )


def resolve_biofix(
    accumulation: AccumulationParams,
    *,
    time: Any,
    observed: Any = None,
) -> int:
    """Turn the parameters' biofix rule into a position on this time axis.

    A fixed calendar date needs only the axis. An observed event needs the
    observation, and refuses when one is required and absent -- only an
    observation can anchor a season, and this library never invents one.
    """
    rule: BiofixRule | None = accumulation.biofix
    if rule is None:
        return 0
    _labeled.check_time_axis(time)
    return _labeled.position_of(time, rule, observed=observed)


def phenology(
    tmin: Any,
    tmax: Any,
    *,
    accumulation: AccumulationParams,
    stage_params: StageParams,
    start: Any = None,
    tmin_next: Any = None,
    carry_attrs: list[str] | None = None,
    input_id: str | None = None,
) -> Any:
    """Temperatures in, life stages out, in one call.

    Calls :func:`daily_gdd`, then :func:`accumulate`, then :func:`stage_index`,
    in that order, and does nothing else. It computes nothing of its own --
    arithmetic here would be a second implementation of the same sums, arriving
    because a convenience function looked harmless.

    **It assumes a single cohort with zero banked age**, which is the
    published-model case. A caller who knows that is wrong for their species --
    a population that overwintered partway through a stage, say -- should run the
    three steps and pass their own cohorts to :func:`stage_index` or
    :func:`stage_distribution`. Zero here is the absence of a biological claim
    rather than a quiet one.

    A convenience rather than the primary shape. It discards the cumulative
    array, so a caller wanting more than one answer from a season should run the
    steps and keep it -- one call for one question, three for several.
    """
    daily = daily_gdd(
        tmin,
        tmax,
        accumulation=accumulation,
        tmin_next=tmin_next,
        carry_attrs=carry_attrs,
        input_id=input_id,
    )
    cumulative_gdd = accumulate(
        daily,
        accumulation=accumulation,
        start=start,
        carry_attrs=carry_attrs,
        input_id=input_id,
    )
    return stage_index(
        cumulative_gdd,
        stage_params=stage_params,
        carry_attrs=carry_attrs,
        input_id=input_id,
    )
