"""Property-based invariants, depending on no reference implementation.

Each of these was probed numerically before it was written down. One candidate
did not survive that probe and is recorded at the bottom as a property that is
deliberately NOT asserted, with the measurement that killed it.

Ranges are constrained to physically plausible temperatures. Left unconstrained
the generator produces subnormals and infinities, and the tolerance-based
invariants then fail for reasons having nothing to do with degree days.
"""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from gddkit import _kernels

SINGLE_METHODS = ["average", "single_triangle", "single_sine", "baskerville_emin"]
DOUBLE_METHODS = ["double_triangle", "double_sine"]
CURVE_METHODS = ["single_triangle", "single_sine", "double_triangle", "double_sine"]
ALL_METHODS = SINGLE_METHODS + DOUBLE_METHODS

# Subnormals are excluded as well as infinities. A generator left to itself
# offers values like -5e-324, which is inside any plausible temperature range
# and is still a number no thermometer produced; asserting against it tests the
# floating-point format rather than the method.
temperatures = st.floats(
    min_value=-40.0,
    max_value=60.0,
    allow_nan=False,
    allow_infinity=False,
    allow_subnormal=False,
)
thresholds = st.floats(
    min_value=-10.0,
    max_value=40.0,
    allow_nan=False,
    allow_infinity=False,
    allow_subnormal=False,
)


def run(tmin, tmax, method, base, upper=None, cutoff=None, tmin_next=None):
    # The day's mean, so the second half-day genuinely differs from the first.
    # Substituting `tmin` made `(area(tmin, tmax) + area(tmin, tmax)) / 2` equal
    # `area(tmin, tmax)` -- arithmetically the single-curve method -- so every
    # invariant below was asserted about `double_sine` at exactly the input
    # where the second half cannot differ, while reading as though it covered
    # the method.
    if method in DOUBLE_METHODS and tmin_next is None:
        tmin_next = (tmin + tmax) / 2.0
    return float(
        np.asarray(
            _kernels.daily(
                np.array([tmin]),
                np.array([tmax]),
                method=method,
                base=base,
                upper=upper,
                cutoff=cutoff,
                tmin_next=None if tmin_next is None else np.array([tmin_next]),
            )
        )[0]
    )


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=300)
@pytest.mark.parametrize("method", ALL_METHODS)
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_a_day_is_never_negative(
    method: str, cutoff: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """An insect does not undevelop. Every method, every cutoff."""
    if method == "average" and cutoff == "vertical":
        pytest.skip("the averaging method refuses the vertical cutoff")
    assert run(tmin, tmin + span, method, base, base + span_up, cutoff) >= 0.0


@given(tmin=temperatures, span=st.floats(0.0, 40.0), gap=st.floats(0.0, 30.0))
@settings(max_examples=200)
@pytest.mark.parametrize("method", ALL_METHODS)
def test_a_day_entirely_below_the_base_contributes_nothing(
    method: str, tmin: float, span: float, gap: float
) -> None:
    """A cold day contributes nothing, and a season of them must not drift.

    Bounded rather than exactly zero, and the bound is why. Where a threshold
    sits exactly on the daily maximum the sine method evaluates a difference of
    two quantities that are equal in exact arithmetic and computed differently
    in floating point, leaving dust of order 1e-23. A season of such days
    accumulates about 1e-20 degree days, so the invariant this protects -- that
    cold days cannot move a prediction -- holds; asserting bitwise zero would
    be asserting floating-point luck instead.
    """
    tmax = tmin + span
    base = tmax + gap
    assert abs(run(tmin, tmax, method, base, base + 10.0, "horizontal")) <= 1e-12


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=300)
@pytest.mark.parametrize("method", CURVE_METHODS)
def test_vertical_never_exceeds_horizontal_and_horizontal_never_exceeds_uncapped(
    method: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """Ordering the three treatments of heat above the threshold.

    Vertical discards that heat, horizontal counts it at a constant rate, and
    no cutoff counts all of it. Nothing about the day can reorder them.
    """
    tmax, upper = tmin + span, base + span_up
    vertical = run(tmin, tmax, method, base, upper, "vertical")
    horizontal = run(tmin, tmax, method, base, upper, "horizontal")
    uncapped = run(tmin, tmax, method, base, None, None)
    assert vertical <= horizontal + 1e-9
    assert horizontal <= uncapped + 1e-9


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=300)
@pytest.mark.parametrize("method", ALL_METHODS)
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_a_capped_day_cannot_exceed_the_thermal_window(
    method: str, cutoff: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """With an upper threshold in play no day can be worth more than the whole
    window between the thresholds. This is the property the averaging method
    lacked until its horizontal cutoff was defined to give it."""
    if method == "average" and cutoff == "vertical":
        pytest.skip("the averaging method refuses the vertical cutoff")
    upper = base + span_up
    assert run(tmin, tmin + span, method, base, upper, cutoff) <= (upper - base) + 1e-9


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds)
@settings(max_examples=200)
def test_the_uncapped_average_can_exceed_the_window_and_that_is_the_published_method(
    tmin: float, span: float, base: float
) -> None:
    """The other half of the previous test, stated so the asymmetry is deliberate
    rather than an oversight. Zalom's averaging ignores the upper threshold."""
    tmax = tmin + span
    assert run(tmin, tmax, "average", base, None, None) == pytest.approx(
        max(0.0, (tmin + tmax) / 2.0 - base), abs=1e-12
    )


@given(
    base=thresholds,
    low_gap=st.floats(0.1, 20.0),
    high_gap=st.floats(0.1, 20.0),
    span_up=st.floats(40.1, 60.0),
)
@settings(max_examples=200)
@pytest.mark.parametrize("method", SINGLE_METHODS)
def test_a_day_entirely_between_the_thresholds_is_exactly_the_mean_minus_the_base(
    method: str, base: float, low_gap: float, high_gap: float, span_up: float
) -> None:
    """Where every single-curve method must agree, and the only place they do.

    The double methods reach the same value only when the following day's
    minimum equals the day's own, which the next test covers.
    """
    tmin = base + low_gap
    tmax = tmin + high_gap
    upper = base + span_up
    assume(tmax < upper)
    expected = (tmin + tmax) / 2.0 - base
    assert run(tmin, tmax, method, base, upper, "horizontal") == pytest.approx(expected, abs=1e-9)


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=300)
@pytest.mark.parametrize(
    ("double", "single"), [("double_sine", "single_sine"), ("double_triangle", "single_triangle")]
)
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_a_double_method_collapses_to_its_single_when_tomorrow_repeats_today(
    double: str, single: str, cutoff: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """Both half-days become the same half-day, so the pair is the single method.

    This is the relationship another package reaches by silently substituting
    the day's own minimum for a missing successor. Pinning it here as arithmetic
    is what makes the separate refusal to substitute meaningful rather than
    arbitrary.
    """
    tmax, upper = tmin + span, base + span_up
    assert run(tmin, tmax, double, base, upper, cutoff, tmin_next=tmin) == pytest.approx(
        run(tmin, tmax, single, base, upper, cutoff), abs=1e-9
    )


@given(tmin=temperatures, span=st.floats(0.0, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=300)
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_baskerville_emin_is_the_single_sine(
    cutoff: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """The 1969 paper presents one method and it is the single sine."""
    tmax, upper = tmin + span, base + span_up
    assert run(tmin, tmax, "baskerville_emin", base, upper, cutoff) == run(
        tmin, tmax, "single_sine", base, upper, cutoff
    )


@given(
    tmin=st.floats(-30.0, 40.0),
    span=st.floats(0.5, 30.0),
    base=st.floats(-5.0, 30.0),
    span_up=st.floats(0.1, 30.0),
)
@settings(max_examples=300)
@pytest.mark.parametrize("method", ALL_METHODS)
@pytest.mark.parametrize("cutoff", ["horizontal", "vertical"])
def test_fahrenheit_equals_one_point_eight_times_celsius(
    method: str, cutoff: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """The invariant that makes the units rule a correctness feature.

    Every method is homogeneous of degree one in temperature differences and
    invariant to the shift, so converting the inputs to Fahrenheit multiplies
    the answer by exactly 1.8. A method that broke this would be one where
    mixing scales produces a plausible wrong number rather than a wrong shape.

    The diurnal range is held at half a degree or more, which is a statement
    about days rather than about floating point. Converting the inputs moves
    each by an ulp, and where the range is itself near zero -- a day of 1e-7
    degrees, which no thermometer has ever reported -- that ulp decides which
    side of the upper threshold an essentially flat day falls on. The vertical
    cutoff then multiplies the resulting swing in the fraction above the
    threshold by the whole thermal window. The sensitivity is real and belongs
    to that configuration; excluding a range no day has is honest, while
    widening the bound to cover it would have hidden any genuine failure to
    scale.
    """
    if method == "average" and cutoff == "vertical":
        pytest.skip("the averaging method refuses the vertical cutoff")
    tmax, upper = tmin + span, base + span_up

    def to_f(celsius: float) -> float:
        return celsius * 1.8 + 32.0

    celsius_value = run(tmin, tmax, method, base, upper, cutoff)
    fahrenheit_value = run(to_f(tmin), to_f(tmax), method, to_f(base), to_f(upper), cutoff)
    # The bound is set by arcsin, not by the conversion, and it was measured
    # rather than tuned. Its derivative goes as 1 / sqrt(1 - x^2), so it
    # diverges at the ends of its domain -- which is exactly where a threshold
    # sitting on the daily maximum puts it. Converting the inputs moves the
    # ratio by about 2e-14 there, and arcsin turns that into 2e-7 in the angle
    # and 1.6e-6 in the day: measured on tmin 14.0, tmax 14.5, base 0, upper
    # 14.5, where the day's maximum touches the upper threshold exactly.
    #
    # So the bound is 1e-5. It is not slack. A genuine failure to scale is a
    # multiplicative error -- forgetting the 1.8 entirely, or converting a
    # difference as though it were a reading -- and shows up in the first or
    # second significant figure, four orders of magnitude above this.
    assert fahrenheit_value == pytest.approx(celsius_value * 1.8, abs=1e-5, rel=1e-9)


@pytest.mark.parametrize("method", SINGLE_METHODS + DOUBLE_METHODS)
@pytest.mark.parametrize("missing_in", ["tmin", "tmax", "tmin_next"])
def test_a_missing_value_propagates(method: str, missing_in: str) -> None:
    """NaN in, NaN out. Never zero, never filled, never interpolated."""
    if missing_in == "tmin_next" and method not in DOUBLE_METHODS:
        pytest.skip("only the double methods read the following day's minimum")
    values = {"tmin": 10.0, "tmax": 25.0, "tmin_next": 12.0}
    values[missing_in] = float("nan")
    got = run(
        values["tmin"],
        values["tmax"],
        method,
        5.0,
        30.0,
        "horizontal",
        tmin_next=values["tmin_next"] if method in DOUBLE_METHODS else None,
    )
    assert np.isnan(got)


@given(tmin=temperatures, span=st.floats(0.1, 40.0), base=thresholds, span_up=st.floats(0.1, 40.0))
@settings(max_examples=200)
@pytest.mark.parametrize("method", CURVE_METHODS)
def test_monotonic_in_tmax_under_no_cutoff_and_under_horizontal(
    method: str, tmin: float, span: float, base: float, span_up: float
) -> None:
    """A warmer day develops at least as much -- but only when heat above the
    upper threshold is counted or absent. See the note below on vertical."""
    tmax = tmin + span
    for upper, cutoff in [(None, None), (base + span_up, "horizontal")]:
        cooler = run(tmin, tmax, method, base, upper, cutoff)
        warmer = run(tmin, tmax + 1.0, method, base, upper, cutoff)
        assert warmer >= cooler - 1e-9


def test_monotonicity_is_deliberately_not_asserted_under_the_vertical_cutoff() -> None:
    """A property NOT held, pinned so nobody adds it back.

    Under a vertical cutoff a hotter day can develop LESS, because heat above
    the upper threshold arrests development rather than merely failing to
    accelerate it. That is the cutoff working, not a bug. The requirements
    listed monotonicity without qualification and were corrected.

    This test asserts the non-monotonicity, so if an implementation ever became
    monotonic under vertical -- which would mean the cutoff had stopped
    discarding that heat -- it fails.
    """
    base, upper = 10.0, 20.0
    values = [
        run(11.0, tmax, "single_sine", base, upper, "vertical")
        for tmax in [19.0, 20.0, 21.0, 24.0, 30.0]
    ]
    assert any(later < earlier - 1e-6 for earlier, later in zip(values, values[1:], strict=True)), (
        "expected a hotter day to score less somewhere under the vertical cutoff"
    )


def test_the_double_methods_are_exercised_as_double_methods() -> None:
    """A guard on the helper above, not on the library.

    With `tmin_next` equal to the day's own minimum a double method reduces to
    the single one exactly, so every parametrised invariant in this file would
    still pass with the second half-day removed entirely. This asserts the
    helper feeds them something the second half can disagree about.
    """
    for double, single in (("double_sine", "single_sine"), ("double_triangle", "single_triangle")):
        doubled = run(6.0, 26.0, double, base=10.0)
        singled = run(6.0, 26.0, single, base=10.0)
        assert doubled != singled, (
            f"{double} returned the {single} answer, so the second half-day is not "
            f"being exercised and every invariant here is weaker than it reads"
        )
