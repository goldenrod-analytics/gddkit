"""The two degenerate cases, which occur in real gridded data and fail quietly.

Both are guarded inside the arithmetic rather than in validation, because
identifying which cells are degenerate produces a mask, and applying different
treatment per cell is the construct that would cost the array-generic property.
So these tests are about the numbers AND about the absence of warnings: a
RuntimeWarning here marks a guard that was never put in, and suppressing it
would hide the only signal.
"""

from __future__ import annotations

import warnings

import numpy as np
import pytest

from gddkit import _kernels

ALL_METHODS = [
    "average",
    "single_triangle",
    "single_sine",
    "double_triangle",
    "double_sine",
    "baskerville_emin",
]


def run_series(tmin, tmax, method, base, upper, cutoff, tmin_next=None):
    tmin, tmax = np.asarray(tmin, dtype=float), np.asarray(tmax, dtype=float)
    # The day's mean, so the second half-day genuinely differs from the first.
    # Substituting `tmin` made `(area(tmin, tmax) + area(tmin, tmax)) / 2` equal
    # `area(tmin, tmax)` -- arithmetically the single-curve method -- so every
    # invariant below was asserted about `double_sine` at exactly the input
    # where the second half cannot differ, while reading as though it covered
    # the method.
    if method.startswith("double") and tmin_next is None:
        tmin_next = (tmin + tmax) / 2.0
    return np.asarray(
        _kernels.daily(
            tmin,
            tmax,
            method=method,
            base=base,
            upper=upper,
            cutoff=cutoff,
            tmin_next=None if tmin_next is None else np.asarray(tmin_next, dtype=float),
        )
    )


# --------------------------------------------------------------- zero amplitude


@pytest.mark.parametrize("method", ALL_METHODS)
@pytest.mark.parametrize("temperature", [-5.0, 0.0, 12.0, 25.0, 40.0])
def test_a_day_with_no_diurnal_range_gives_the_simple_average_limit(
    method: str, temperature: float
) -> None:
    """When tmax equals tmin the sine and triangle divisors vanish. The correct
    limit is the simple-average result, and every method must reach it.

    Flat cells are where fill values sit, so this is the common case on a real
    grid rather than a curiosity.
    """
    base, upper = 10.0, 30.0
    got = run_series([temperature], [temperature], method, base, upper, "horizontal")
    expected = max(0.0, min(temperature, upper) - base)
    assert float(got[0]) == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("method", ALL_METHODS)
def test_a_flat_day_raises_no_numerical_warning(method: str) -> None:
    """The guard must be at the expression, not a suppressed warning around it."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run_series([20.0, 20.0], [20.0, 20.0], method, 10.0, 30.0, "horizontal")


# ------------------------------------------------------------- arcsin boundary


@pytest.mark.parametrize("method", ["single_sine", "double_sine", "baskerville_emin"])
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_a_threshold_sitting_exactly_on_the_daily_minimum_or_maximum(
    method: str, cutoff: str
) -> None:
    """The arcsin argument reaches exactly +/-1 here, and rounding pushes it just
    outside on real data. Neither a missing value nor a warning is acceptable."""
    tmin, tmax = 10.0, 30.0
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for base, upper in [
            (tmin, 40.0),  # base exactly on the daily minimum
            (tmax, 40.0),  # base exactly on the daily maximum
            (0.0, tmin),  # upper exactly on the daily minimum
            (0.0, tmax),  # upper exactly on the daily maximum
        ]:
            got = run_series([tmin], [tmax], method, base, upper, cutoff)
            assert np.isfinite(got).all(), f"base={base} upper={upper} gave {got}"


@pytest.mark.parametrize("method", ["single_sine", "single_triangle"])
def test_the_value_is_continuous_as_a_threshold_crosses_the_daily_minimum(
    method: str,
) -> None:
    """Approaching the boundary from either side must meet at the boundary.

    A branch written as an if-test would be discontinuous here if either side
    were wrong, and the discontinuity is what a caller would see as a cell that
    jumps between neighbouring days.
    """
    tmin, tmax = 10.0, 30.0
    below = run_series([tmin], [tmax], method, tmin - 1e-7, 40.0, "horizontal")[0]
    at = run_series([tmin], [tmax], method, tmin, 40.0, "horizontal")[0]
    above = run_series([tmin], [tmax], method, tmin + 1e-7, 40.0, "horizontal")[0]
    assert at == pytest.approx(below, abs=1e-5)
    assert at == pytest.approx(above, abs=1e-5)


@pytest.mark.parametrize("method", ["single_sine", "single_triangle"])
def test_the_value_is_continuous_as_a_threshold_crosses_the_daily_maximum(
    method: str,
) -> None:
    tmin, tmax = 10.0, 30.0
    below = run_series([tmin], [tmax], method, tmax - 1e-7, 40.0, "horizontal")[0]
    at = run_series([tmin], [tmax], method, tmax, 40.0, "horizontal")[0]
    above = run_series([tmin], [tmax], method, tmax + 1e-7, 40.0, "horizontal")[0]
    assert at == pytest.approx(below, abs=1e-5)
    assert at == pytest.approx(above, abs=1e-5)


@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_one_expression_covers_every_geometric_case_with_no_branch(cutoff: str) -> None:
    """All six ways a day can sit against two thresholds, evaluated in one call.

    Allen 1976 observed that his general case reduces to the others when a
    crossing angle reaches the end of its range; clipping the arcsin argument
    makes that automatic. If the kernel ever grew a branch on the data, a mixed
    array like this would be where it showed.
    """
    base, upper = 10.0, 20.0
    tmin = np.array([25.0, -5.0, 12.0, 5.0, 15.0, 5.0])
    tmax = np.array([30.0, 0.0, 18.0, 15.0, 25.0, 25.0])
    #                above  below between cut-lo cut-hi  cut-both

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        got = run_series(tmin, tmax, "single_sine", base, upper, cutoff)

    assert np.isfinite(got).all()
    assert got[0] == pytest.approx((upper - base) if cutoff == "horizontal" else 0.0, abs=1e-9)
    assert got[1] == 0.0
    assert got[2] == pytest.approx((12.0 + 18.0) / 2.0 - base, abs=1e-9)


def test_a_missing_value_does_not_contaminate_its_neighbours() -> None:
    """Elementwise means elementwise. A hole in one day leaves the others alone."""
    tmin = np.array([10.0, np.nan, 12.0])
    tmax = np.array([25.0, 28.0, 26.0])
    got = run_series(tmin, tmax, "single_sine", 5.0, 30.0, "horizontal")
    assert np.isfinite(got[0]) and np.isnan(got[1]) and np.isfinite(got[2])
