"""Everything label-specific. No arithmetic, and no kernel is wrapped here.

**On the way in** this reads and validates the two contract attributes, refuses a
time axis that is not consecutive daily dates, and turns a calendar date into a
position -- which is what resolving a biofix needs and what a plain array cannot
offer, having no dates.

**On the way out** it builds the output's metadata from scratch and attaches
whatever the caller asked to carry.

**Metadata is constructed, never inherited.** xarray keeps the attributes its
operands agree on, dropping only those they disagree on, so the danger is not
that output metadata goes missing -- it is that a degree-day array inherits
``units: "degC"`` and carries a confident, false claim to be a temperature. The
rule is not "overwrite what no longer applies", which describes the output as the
input's metadata with corrections and fails open. Anything describing the values
is built from what the operation did, starting from nothing; source provenance is
carried, under the rule below, and never interpreted.

xarray is imported as ``xarray`` rather than the conventional alias, so a reader
cannot mistake library code for a consumer's script.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Any, Final

import numpy as np

from ._biofix import BiofixRule, FixedDate, ObservedEvent, PrecedingStage
from ._errors import (
    BiofixUnresolved,
    ContractAttributeMissing,
    ParameterError,
    ProvenanceWarning,
    TimeAxisError,
    UnitsError,
)

__all__ = ["Contract", "check_time_axis", "position_of", "TIME_NAME", "read_contract", "time_dim"]

#: The neutral name, and the source-prefixed one it bridges to.
#:
#: **The fallback is temporary and should be removed.** The sibling package will
#: stamp the neutral name alongside the prefixed one; once a release doing so is
#: the oldest one supported here, this has nothing left to bridge. A reader
#: finding it after that should delete it rather than assume it is load-bearing.
#: Reading only the prefixed name would be the data-source-specific code the
#: non-goals exclude permanently -- this library takes temperatures from anywhere.
_DAY_DEFINITION_NAMES: Final = ("day_definition", "prism_day_definition")

#: Read and reconstructed rather than carried, so they are not offered to a
#: caller as provenance they could ask to keep.
_CONTRACT_ATTRS: Final = frozenset({"units", *_DAY_DEFINITION_NAMES})

#: The one input dimension this library names. The design always said so; the
#: code identified it by position instead, which is the disagreement this
#: constant closes.
TIME_NAME: Final = "time"

#: The CF-conventional spellings of the units this library meets, folded to one
#: name each. Requirements says to accept them case-insensitively; only the case
#: folding was implemented, so ``degC`` against ``degree_Celsius`` was refused as
#: a disagreement between two arrays holding the same unit.
#:
#: **The spelling is not ours to choose.** The sibling package sets ``units``
#: from the raster's own metadata, and a source is free to write whichever of
#: these it likes. This table decides only what counts as the same unit; nothing
#: is ever converted, and two genuinely different units are still refused.
_UNIT_ALIASES: Final = {
    "degc": "degC",
    "deg_c": "degC",
    "c": "degC",
    "celsius": "degC",
    "degree_celsius": "degC",
    "degrees_celsius": "degC",
    "degrees c": "degC",
    "degreesc": "degC",
    "degf": "degF",
    "deg_f": "degF",
    "f": "degF",
    "fahrenheit": "degF",
    "degree_fahrenheit": "degF",
    "degrees_fahrenheit": "degF",
    "degrees f": "degF",
    "degreesf": "degF",
    "k": "K",
    "degk": "K",
    "kelvin": "K",
}


def canonical_units(units: str) -> str:
    """One name per unit, so equality is about the unit and not the spelling."""
    folded = units.strip().lower()
    return _UNIT_ALIASES.get(folded, folded)


_ONE_DAY: Final = np.timedelta64(1, "D")


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("gddkit")
    except PackageNotFoundError:  # pragma: no cover - only in a source tree
        return "0.0.0+unknown"


@dataclass(frozen=True)
class Contract:
    """The two attributes that must be present, and are read."""

    units: str
    day_definition: str


def _attr(array: Any, names: tuple[str, ...]) -> str | None:
    for name in names:
        value = array.attrs.get(name)
        if value is not None:
            return str(value)
    return None


def read_contract(*arrays: Any) -> Contract:
    """Read the two contract attributes, refusing input missing or disagreeing.

    Units, because a sum computed on Fahrenheit is a different number from one
    computed on Celsius. And the day definition, because a sum over days ending
    at 12Z and one over local midnight are different numbers with nothing in the
    array to tell them apart -- the same class of error, and harder to spot.

    The day-definition value is opaque: compared for equality and required
    present, never parsed. This library takes temperatures from anywhere and has
    no vocabulary of its own for how a source bounds a day.
    """
    seen_units: list[str] = []
    for array in arrays:
        units = _attr(array, ("units",))
        if units is None:
            raise UnitsError(
                "an input has no `units` attribute. Units are enforced and never "
                "inferred: a degree-day sum computed on Fahrenheit is a different "
                "number from one computed on Celsius, and nothing about the wrong "
                "answer would look wrong."
            )
        seen_units.append(units)

    if len({canonical_units(units) for units in seen_units}) > 1:
        raise UnitsError(
            "the inputs disagree about units: "
            + ", ".join(repr(units) for units in seen_units)
            + ". They are never converted here, so this cannot be reconciled."
        )

    seen_days: list[str] = []
    for array in arrays:
        day_definition = _attr(array, _DAY_DEFINITION_NAMES)
        if day_definition is None:
            raise ContractAttributeMissing(
                "an input has no day-definition attribute. A total summed over "
                "days ending at 12Z and one summed over local midnight are "
                "different numbers with nothing in the array to tell them apart, "
                "so this is required and never defaulted."
            )
        seen_days.append(day_definition)

    if len(set(seen_days)) > 1:
        raise ContractAttributeMissing(
            "the inputs disagree about the day definition: "
            + ", ".join(repr(value) for value in seen_days)
            + "."
        )

    return Contract(units=seen_units[0], day_definition=seen_days[0])


def time_dim(array: Any) -> str:
    """The name of the time dimension, found by name and never by position.

    **This used to read ``array.dims[0]``.** Half of all gridded products are
    laid out ``(y, x, time)``, and any ``transpose`` or ``stack`` produces that
    ordering too; such an array was refused with a message saying the time axis
    was not in ascending order, which was a statement about the ``y``
    coordinate. Nothing in any document said time had to come first, so a caller
    had no way to learn the rule except by meeting a wrong answer.

    A labelled array carries names, so it can simply be asked. Refusing when the
    name is absent is the honest end of that: the alternative is checking
    whichever dimension happened to come first and reporting a confusing failure
    about it.
    """
    if TIME_NAME in array.dims:
        return TIME_NAME
    present = ", ".join(repr(name) for name in array.dims) or "none"
    raise TimeAxisError(
        f"this input has no dimension named {TIME_NAME!r}; its dimensions are "
        f"{present}. The time axis is found by name rather than by position, so a "
        f"grid held as (y, x, time) reads correctly -- but a dimension this library "
        f"cannot identify would be checked and accumulated as though it were time. "
        f"Rename the time dimension to {TIME_NAME!r}."
    )


def _time_values(array: Any) -> np.ndarray:
    dim = time_dim(array)
    if dim not in array.coords:
        raise TimeAxisError(
            f"the input has no coordinate on its {dim!r} dimension, so its time "
            f"axis cannot be checked"
        )
    return np.asarray(array.coords[dim].values)


def check_time_axis(array: Any) -> None:
    """Refuse a time axis that is not consecutive daily dates.

    Checked because nothing is missing from the values to give a gap away -- a
    skipped week simply accumulates as though the days were consecutive. It
    reads a few hundred dates and never the grid, so a chunked input stays
    unevaluated.
    """
    dates = _time_values(array)
    if dates.size < 2:
        return

    steps = np.diff(dates.astype("datetime64[s]"))
    if np.all(steps == _ONE_DAY.astype("timedelta64[s]")):
        return

    as_seconds = steps.astype(np.int64)
    day_in_seconds = int(_ONE_DAY.astype("timedelta64[s]").astype(np.int64))
    if np.any(as_seconds > 0) and np.all(as_seconds < day_in_seconds):
        # Truncating a sub-day step to whole days gives zero, which used to fall
        # into the branch below and report an axis that "is not in ascending
        # order, or repeats a date" -- neither of which is true of an hourly
        # axis. A message reports what was observed.
        finest = int(as_seconds[as_seconds > 0].min())
        raise TimeAxisError(
            f"the time axis is finer than daily -- its smallest step is "
            f"{finest / 3600:g} hours. This library takes one minimum and one "
            f"maximum per day; summarising sub-daily readings into a day is the "
            f"caller's decision, because where the day boundary falls changes the "
            f"answer and only the caller knows which convention their thresholds "
            f"were fitted under."
        )

    as_days = steps.astype("timedelta64[D]").astype(np.int64)
    if np.any(as_days <= 0):
        raise TimeAxisError(
            "the time axis is not in ascending order, or repeats a date. It must "
            "be consecutive daily dates, in order, with none duplicated."
        )

    largest = int(as_days.max())
    if largest > 1 and np.all(as_days >= 28):
        raise TimeAxisError(
            "the time axis is not daily -- its dates are at least 28 days apart. "
            "This is a correctness rule rather than a missing feature. Degree "
            "days are a nonlinear function of temperature, so degree days "
            "computed from a month's average temperatures are not the sum of "
            "that month's daily degree days, and near the base temperature the "
            "error is total. Aggregating first and computing second gives a "
            "different answer from computing first and aggregating second."
        )

    raise TimeAxisError(
        f"the time axis skips days: the largest gap between consecutive dates is "
        f"{largest} days. It must be consecutive daily dates, with none skipped. "
        f"Repairing a weather record belongs to the application that knows how "
        f"much absence its answer can tolerate."
    )


def position_of(array: Any, rule: BiofixRule, observed: Any = None) -> int:
    """Turn a biofix rule into a position on this array's time axis.

    A fixed calendar date needs only the axis. The other two kinds take a date
    the caller supplies -- an observation, or a crossing date from an earlier run
    under a different base temperature. This never computes one: only an
    observation can anchor a season, and this library does not have one.
    """
    dates = _time_values(array).astype("datetime64[D]")

    if isinstance(rule, FixedDate):
        years = dates.astype("datetime64[Y]").astype(int) + 1970
        wanted = np.array(
            [f"{year:04d}-{rule.month:02d}-{rule.day:02d}" for year in years],
            dtype="datetime64[D]",
        )
        matches = np.flatnonzero(dates == wanted)
        if matches.size == 0:
            raise TimeAxisError(
                f"the biofix rule anchors on {rule.month:02d}-{rule.day:02d}, which "
                f"is not on this time axis ({dates[0]} to {dates[-1]}). It is not "
                f"snapped to the nearest date, because that would anchor the season "
                f"on a day nobody named."
            )
        return int(matches[0])

    if observed is None:
        label = rule.label if isinstance(rule, ObservedEvent) else rule.stage
        raise BiofixUnresolved(
            f"this biofix rule anchors on {label!r}, and no observation was "
            f"supplied. The call is well formed and the data is sound; the season "
            f"simply cannot be anchored without it. Only an observation can break "
            f"that circle, and this library never invents one."
        )

    if not isinstance(rule, (ObservedEvent, PrecedingStage)):
        raise ParameterError(f"unknown biofix rule {type(rule).__name__}")

    wanted_date = np.datetime64(observed, "D")
    matches = np.flatnonzero(dates == wanted_date)
    if matches.size == 0:
        raise TimeAxisError(
            f"the supplied position {wanted_date} is not on this time axis "
            f"({dates[0]} to {dates[-1]})"
        )
    return int(matches[0])


# ---------------------------------------------------------------------------
# Output metadata, built from what the operation did.


def _degree_day_units(units: str) -> str:
    """The input's temperature unit times a day.

    The spelling everyone means, made unambiguous rather than avoided. A degree
    day is a temperature *difference* times a time, and a Celsius degree used as
    a difference is not the same thing as a Celsius reading -- converting one as
    the other turns 1 into 33.8 rather than 1.8. So the declaration below travels
    with it, and a reader told nothing must assume it does not know.
    """
    return f"{units} day"


def common_attrs(
    *, day_definition: str, input_id: str | None, time_span: str, day_count: int
) -> dict[str, Any]:
    """What every output carries, whatever it is.

    The day definition is constructed metadata rather than carried provenance:
    an array that leaves this library without saying which convention produced it
    has the failure that is the same class as mixing degree scales.

    ``input_id`` is stamped verbatim. The library does not compute one -- hashing
    the values would evaluate a chunked input, hashing a source's own per-date
    hashes puts us back into reading source-specific fields, and hashing shape
    and time span alone is weaker than it looks. The caller knows what identifies
    its inputs.
    """
    attrs: dict[str, Any] = {
        "gddkit_version": _version(),
        "day_definition": day_definition,
        "time_span": time_span,
        "day_count": day_count,
    }
    if input_id is not None:
        attrs["input_id"] = input_id
    return attrs


def _method_attrs(accumulation: Any, units: str) -> dict[str, Any]:
    """How the numbers were produced: method, thresholds, cutoff, and version.

    The thresholds carry their units explicitly. Inside the kernels they are
    assumed to be in the same units as the temperatures and nothing converts, so
    a reader looking at ``base_temp: 10.0`` needs to be told which 10 that is.
    """
    if accumulation is None:
        return {}
    attrs: dict[str, Any] = {
        "gdd_method": accumulation.method,
        "base_temp": accumulation.base_temp,
        "threshold_units": units,
    }
    if accumulation.upper_temp is not None:
        attrs["upper_temp"] = accumulation.upper_temp
    if accumulation.cutoff is not None:
        attrs["cutoff"] = accumulation.cutoff
    attrs["parameter_version"] = accumulation.version
    return attrs


def daily_attrs(*, units: str, accumulation: Any) -> dict[str, Any]:
    """One day's degree days: a temperature excess over one day."""
    return {
        "units": _degree_day_units(units),
        "units_metadata": "temperature: difference",
        "long_name": "daily degree days",
        **_method_attrs(accumulation, units),
    }


def accumulated_attrs(
    *, degree_day_units: str, threshold_units: str, accumulation: Any, start: Any
) -> dict[str, Any]:
    """The same numbers, summed.

    The unit is the same as the daily one, and that is not an exception --
    summing does not change what the numbers are.

    **It takes the degree-day units already derived, not the temperature units.**
    Its input is a daily degree-day array, whose units are already ``degC day``;
    deriving again would produce ``degC day day``. That is what the first version
    did, and no unit test caught it because every one of them called this
    function directly with temperature units rather than through the sequence a
    caller types.
    """
    attrs: dict[str, Any] = {
        "units": degree_day_units,
        "units_metadata": "temperature: difference",
        "long_name": "accumulated degree days",
        **_method_attrs(accumulation, threshold_units),
    }
    attrs["accumulation_start"] = str(start)
    return attrs


def stage_index_attrs(*, stage_names: tuple[str, ...]) -> dict[str, Any]:
    """Which stage a cell is in: a category wearing an integer, not a measurement.

    No units. It carries the values the array can take and what each means, so a
    reader can tell that a 2 is the second instar without holding the parameter
    set alongside, and any reserved value gets a documented home rather than
    folklore.
    """
    return {
        "long_name": "life stage",
        "flag_values": [-2, *range(len(stage_names))],
        "flag_meanings": " ".join(["unknown", *(name.replace(" ", "_") for name in stage_names)]),
    }


def distribution_attrs(*, stage_names: tuple[str, ...]) -> dict[str, Any]:
    """A fraction of the population, with the stage each entry refers to."""
    return {
        "units": "1",
        "long_name": "fraction of the population in each stage",
        "stage_names": list(stage_names),
    }


def crossing_attrs(
    *,
    names: tuple[str, ...],
    anchored_in: tuple[str, ...] = (),
    cohort_offsets: tuple[float, ...] = (),
    cohort_weights: tuple[float, ...] = (),
    marks: str = "the end of the named stage, which the cohort has completed",
    accumulation_start: str | None = None,
) -> dict[str, Any]:
    """Days since the accumulation start, with what the two reserved values mean.

    A count cannot be negative, so neither reserved value reuses anything the
    data could produce, and the final day never stands in for anything.

    **The cohorts are described here because the rows are meaningless without
    them.** The output carries one row per cohort, and asking the caller to keep
    the ``CohortSet`` beside the array to interpret them is the thing attributes
    exist to avoid. They are listed in row order, so zipping is correct rather
    than nearly correct.
    """
    attrs: dict[str, Any] = {
        "units": "day",
        "long_name": "days from the accumulation start to first crossing",
        "flag_values": [-1, -2],
        "flag_meanings": "never_crossed unknown",
        "crossing_names": list(names),
        "cohort_offsets": list(cohort_offsets),
        "cohort_weights": list(cohort_weights),
        # Which end of a stage a name refers to is not guessable from the name,
        # and reading it the wrong way turns "finished being an egg on day 4"
        # into "became an egg on day 4".
        "crossing_names_mark": marks,
    }
    if accumulation_start is not None:
        # The design says a caller converts a count to a date by adding it to the
        # accumulation start, "which the output already carries". It did not.
        attrs["accumulation_start"] = accumulation_start
    if anchored_in:
        attrs["anchored_in_stage"] = list(anchored_in)
    return attrs


# ---------------------------------------------------------------------------
# Source provenance: carried only when the caller names it.


def carried(
    source: dict[str, Any],
    carry_attrs: list[str] | None,
    constructed: set[str] | None = None,
) -> dict[str, Any]:
    """Carry the named attributes, warning about anything dropped.

    **The default carries nothing.** Not "carry what the two inputs agree on",
    which is free and usually right: an attribute whose value differs between two
    inputs cannot describe something they share. It is still a heuristic and
    fails in both directions -- two variables fetched at different moments
    disagree on the fetch time, so real provenance is dropped; two inputs
    agreeing on something untrue of the output keep it. A default that is usually
    right is worse than one that is never wrong, because nobody checks it.

    This library names no source's fields, so it cannot tell which of them stay
    true of a derived array: a PRISM ``tmin`` says ``prism_element: tmin``, and
    carried onto degree days that is simply false. The caller chose the source
    and knows its vocabulary.
    """
    # Neither the contract attributes nor the ones this library stamped itself
    # are source provenance, so neither is something a caller needs telling was
    # dropped. Reporting our own metadata back made the ordinary three-step
    # pipeline warn about nine attributes it had written one step earlier, and a
    # warning that cries wolf gets filtered before the one time it matters.
    ours = _CONTRACT_ATTRS | (constructed or set())
    droppable = {name: value for name, value in source.items() if name not in ours}

    if carry_attrs is None:
        if droppable:
            warnings.warn(
                f"{len(droppable)} attributes on the input were not carried onto "
                f"the result: "
                + ", ".join(repr(name) for name in sorted(droppable))
                + ". This library cannot tell which of them stay true of a derived "
                "array, so it carries none unless asked. Pass carry_attrs=[...] "
                "with the ones to keep, or carry_attrs=[] to accept dropping them "
                "all and silence this.",
                ProvenanceWarning,
                stacklevel=3,
            )
        return {}

    missing = [name for name in carry_attrs if name not in source]
    if missing:
        raise ParameterError(
            "asked to carry "
            + ", ".join(repr(name) for name in missing)
            + ", which the input does not have. Carrying nothing silently would "
            "look like it worked."
        )

    # Any explicit list is silent, empty or not. The distinction the design
    # draws is between omitting the argument and answering it -- "did not say"
    # against "said none" -- not between how much was named. Warning about the
    # remainder when a caller has deliberately picked two of six would be noise
    # they could only silence by listing all six and discarding four.
    return {name: source[name] for name in carry_attrs}
