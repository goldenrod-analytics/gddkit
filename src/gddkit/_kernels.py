"""The per-day methods.

**Thresholds are assumed to be in the same units as the temperatures, and no
conversion happens here.** Mixing scales produces a plausible wrong number
rather than an error, which is why the labelled layer treats units as a
correctness feature. Nothing in this module reads an attribute.

**Composed only of true universal functions** -- the arithmetic operators,
``maximum``, ``minimum``, ``absolute``, ``arcsin`` and ``cos``. That is the
whole mechanism behind one implementation serving a plain array, a chunked
array and a labelled array. ``np.clip`` and ``np.where`` are excluded: neither
is a universal function, and on a chunked labelled array ``np.clip`` returns
the right numbers, silently evaluates the whole graph, and strips every
attribute.

Sources, read before any of this was written and recorded in
``tests/data/method_definitions_read.md``:

- the half-day sine formulas, and that the general case covers the others when
  a crossing angle reaches the end of its range -- Allen 1976, Table 1
- both cutoffs -- Baskerville & Emin 1969, cases 3 and 4
- the triangle forms, and validation values for all four curve methods --
  Zalom et al. 1983, Tables 3 to 7
- that the averaging method as published carries no upper threshold -- Zalom
  et al. 1983
"""

from __future__ import annotations

import math
import warnings
from typing import Any

import numpy as np

from . import _cutoffs
from ._errors import InvertedDayWarning, UnknownMethod

__all__ = ["DOUBLE_METHODS", "METHODS", "daily"]

#: Dispatched on a string. Methods are functions and there is no registry: the
#: whole set is on the order of 150 lines, and the machinery should match that
#: scale.
METHODS: tuple[str, ...] = (
    "average",
    "single_triangle",
    "single_sine",
    "double_triangle",
    "double_sine",
    "baskerville_emin",
)

DOUBLE_METHODS = frozenset({"double_triangle", "double_sine"})

#: Floors a divisor that would otherwise be zero. Every ratio guarded by it is
#: bounded by construction, so this can be the smallest normal float without
#: risking an overflow in the division.
_TINY = float(np.finfo(np.float64).tiny)

_HALF_PI = math.pi / 2.0


def _saturating_ratio(numerator: Any, scale: Any) -> Any:
    """``numerator / scale``, saturated at -1 and 1, without a branch or a clip.

    Dividing by ``max(|numerator|, scale)`` gives exactly what clipping the
    ratio to ``[-1, 1]`` would: where the numerator is smaller than the scale
    the divisor is the scale and the ratio is the true one; where it is larger
    the ratio is the numerator over its own magnitude, which is its sign.

    Two things fall out. The result cannot exceed one in magnitude, so the
    division cannot overflow whatever the inputs. And a day with no diurnal
    range needs no special case: the scale is zero, the divisor becomes the
    numerator's magnitude, and the ratio saturates -- which is the answer for a
    day lying wholly to one side of a threshold.

    The floor below matters only when the numerator and the scale are both
    zero, which is a flat day sitting exactly on a threshold.
    """
    divisor = np.maximum(np.maximum(np.absolute(numerator), scale), _TINY)
    return numerator / divisor


def _sine_area(tmin: Any, tmax: Any, base: float, upper: float | None, cutoff: str | None) -> Any:
    """One day's degree days under a sine curve fitted to its own minimum and maximum.

    This is Allen 1976 equation 13 -- his general case -- with both crossing
    angles saturated rather than selected. He observed that the general case
    reduces to the others when an angle reaches the end of its range; saturating
    the arcsin argument makes that happen on its own, so a single expression
    covers all six ways a day can sit against two thresholds with no branch on
    the data and no mask allocated.

    Returned for a whole day. Allen's formulas are half-day, and the symmetry of
    the sine curve is why doubling one is the same as summing two identical ones.
    """
    mean = (tmax + tmin) / 2.0
    amplitude = (tmax - tmin) / 2.0

    theta_base = np.arcsin(_saturating_ratio(base - mean, amplitude))

    if upper is None:
        theta_upper: Any = _HALF_PI
        above: Any = 0.0
    else:
        theta_upper = np.arcsin(_saturating_ratio(upper - mean, amplitude))
        above = (upper - base) * (_HALF_PI - theta_upper)

    between = (mean - base) * (theta_upper - theta_base) + amplitude * (
        np.cos(theta_base) - np.cos(theta_upper)
    )

    # Baskerville & Emin case 4: no heat for the period above the upper limit.
    if cutoff == _cutoffs.VERTICAL:
        return between / math.pi

    # Their case 3: heat accrues at a constant rate above it.
    return (between + above) / math.pi


def _triangle_area_above(tmin: Any, tmax: Any, threshold: float) -> Any:
    """Area of one day's triangle lying above ``threshold``, per whole day.

    The three cases Zalom prints -- nothing above, a corner above, the whole day
    above -- written as one expression. ``clamped`` is the part of the excess
    that the rising limb actually spends crossing the threshold, and the second
    term carries whatever is left over once the whole day clears it.
    """
    excess = tmax - threshold
    span = tmax - tmin
    guarded_span = np.maximum(span, _TINY)
    clamped = np.minimum(np.maximum(excess, 0.0), guarded_span)
    return clamped * clamped / (2.0 * guarded_span) + np.maximum(excess - span, 0.0)


def _triangle_fraction_above(tmin: Any, tmax: Any, threshold: float) -> Any:
    """Fraction of one day spent above ``threshold``.

    Only the vertical cutoff needs this, to remove the development that would
    otherwise be credited to the time above the threshold. The clamp is against
    the guarded span rather than the raw one so that a flat day above the
    threshold reports all of itself rather than none: with a span of zero the
    numerator and divisor become the same floor and the fraction is one.
    """
    excess = tmax - threshold
    guarded_span = np.maximum(tmax - tmin, _TINY)
    return np.minimum(np.maximum(excess, 0.0), guarded_span) / guarded_span


def _triangle_area(
    tmin: Any, tmax: Any, base: float, upper: float | None, cutoff: str | None
) -> Any:
    """One day's degree days under a triangle rising from its minimum to its maximum."""
    area = _triangle_area_above(tmin, tmax, base)
    if upper is None:
        return area

    area = area - _triangle_area_above(tmin, tmax, upper)
    if cutoff == _cutoffs.VERTICAL:
        area = area - (upper - base) * _triangle_fraction_above(tmin, tmax, upper)
    return area


def _average(tmin: Any, tmax: Any, base: float, upper: float | None, cutoff: str | None) -> Any:
    """The averaging method.

    With no cutoff this is the method exactly as Zalom et al. published it:
    "This averaging method ignores the upper threshold."

    Under the horizontal cutoff the mean is clamped into the thermal window
    first, which is ``min(uncapped value, upper - base)`` exactly rather than
    approximately. That is the smallest change giving this method the property
    every other one here already has -- a day cannot be worth more than the
    whole window. It does not reproduce the sine or the triangle and is not
    trying to: this method fits no curve, so it cannot ask how a day was shaped.
    """
    mean = (tmax + tmin) / 2.0
    if upper is not None:
        mean = np.minimum(mean, upper)
    return np.maximum(mean - base, 0.0)


def _floor_at_zero(value: Any) -> Any:
    """A day's degree days have a lower bound of zero.

    The reason is biological rather than numerical: an insect does not
    undevelop, so a model whose accumulated age can fall is modelling something
    that does not happen. Both shipped cutoffs are non-negative by construction,
    so what this removes is cancellation dust of the order of 1e-15 near the
    thresholds -- but it removes it at the point where the guarantee is made
    rather than leaving every caller to notice a total that ticked backwards.

    ``maximum`` propagates a missing value, so an absent day stays absent.
    """
    return np.maximum(value, 0.0)


def _warn_if_the_day_is_inverted(tmin: Any, tmax: Any) -> None:
    """Report a day whose maximum is below its minimum, and name no cause.

    Swapped or quality-flagged station data is a real thing to meet, and the
    methods do not agree about it: for tmin=25, tmax=15, base=10, upper=30 the
    averaging and single-sine methods give 10.0 and the single triangle gives
    15.0. A plausible wrong number is the failure mode this library is built
    against, so it is worth saying out loud.

    **A warning rather than a refusal, and only where the values are already in
    memory.** Detecting it means reading them, and reading a chunked array
    evaluates it -- which would cost the laziness the whole design is arranged
    around in order to raise something the caller may not want. That is the same
    trade the stage-advance warning makes, recorded in the same way: the check
    runs where the data is at hand and is skipped where it is not.
    """
    if tmin is None or tmax is None:
        return
    for array in (tmin, tmax):
        underlying = getattr(array, "data", array) if _is_labelled(array) else array
        if type(underlying).__module__.startswith("dask"):
            return
    try:
        low = np.asarray(tmin.values if _is_labelled(tmin) else tmin, dtype=float)
        high = np.asarray(tmax.values if _is_labelled(tmax) else tmax, dtype=float)
    except (TypeError, ValueError):  # pragma: no cover - not array-like
        return
    inverted = int(np.count_nonzero(high < low))
    if inverted:
        warnings.warn(
            f"{inverted} day(s) have a maximum below their minimum. The methods do "
            f"not agree about such a day -- the averaging and sine methods and the "
            f"triangle methods give different answers -- so the result is a number "
            f"rather than a refusal, and it is not a meaningful one.",
            InvertedDayWarning,
            stacklevel=3,
        )


def _is_labelled(array: Any) -> bool:
    return type(array).__module__.startswith("xarray")


def daily(
    tmin: Any,
    tmax: Any,
    *,
    method: str,
    base: float,
    upper: float | None = None,
    cutoff: str | None = None,
    tmin_next: Any | None = None,
) -> Any:
    """One day's degree days, for each supported method and cutoff.

    ``tmin_next`` is the following day's minimum. Only the double-curve methods
    read it, and for them it is required: substituting the day's own minimum
    would compute the single-curve method and report it under the double one's
    name. A missing value there yields a missing value out, which is what the
    last day of any series gets.

    Returns the type it was given, still unevaluated if it arrived that way.
    """
    _warn_if_the_day_is_inverted(tmin, tmax)
    if method not in METHODS:
        raise UnknownMethod(
            f"unknown method {method!r}. Valid methods are "
            + ", ".join(repr(name) for name in METHODS)
            + "."
        )

    _cutoffs.validate(method=method, upper=upper, cutoff=cutoff)

    if method == "average":
        return _average(tmin, tmax, base, upper, cutoff)

    area = (
        _sine_area
        if method in {"single_sine", "double_sine", "baskerville_emin"}
        else (_triangle_area)
    )

    if method not in DOUBLE_METHODS:
        # Baskerville & Emin 1969 present one method and it is the single sine,
        # so "baskerville_emin" is an alias rather than a sixth implementation.
        return _floor_at_zero(area(tmin, tmax, base, upper, cutoff))

    if tmin_next is None:
        raise UnknownMethod(
            f"the {method!r} method reads the following day's minimum, so tmin_next "
            f"is required. It must not fall back to the single-curve variant: that "
            f"would compute a different method and report it under this name. The "
            f"last day of a series has no successor and should be passed a missing "
            f"value."
        )

    first_half = area(tmin, tmax, base, upper, cutoff)
    second_half = area(tmin_next, tmax, base, upper, cutoff)
    return _floor_at_zero((first_half + second_half) / 2.0)
