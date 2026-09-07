"""Accumulation: a cumulative sum along time, and where a season starts.

Two things here fail silently rather than loudly. The labelled cumulative sum
skips missing values by default, which treats a missing day as zero and gives the
same code two answers chosen by input type. And a caller who forgets to resolve a
biofix accumulates from whatever day their array happens to begin -- no
exception, no missing values, no change of shape, only a predicted date that
comes out early.
"""

from __future__ import annotations

import numpy as np
import pytest

from conftest import INPUT_FORMS, ComputeSpy, is_chunked, to_numpy
from gddkit import _biofix, _engine, _errors, _params

DAILY = np.array([2.0, 3.0, 0.0, 5.0, 4.0, 1.0, 6.0])


def acc(**overrides) -> _params.AccumulationParams:
    kwargs = {
        "base_temp": 10.0,
        "method": "single_sine",
        "upper_temp": 30.0,
        "cutoff": "horizontal",
    }
    kwargs.update(overrides)
    return _params.AccumulationParams(**kwargs)


def accumulate(daily, params=None, **kwargs):
    return _engine.accumulate(daily, accumulation=params or acc(), **kwargs)


# ------------------------------------------------------------- the running sum


def test_the_total_on_a_day_is_the_sum_of_that_day_and_every_day_before_it() -> None:
    got = to_numpy(accumulate(DAILY, start=_biofix.FIRST_DAY))
    np.testing.assert_allclose(got, np.cumsum(DAILY))


def test_a_missing_day_makes_every_later_total_missing() -> None:
    """Never treated as zero. A hole makes that cell's answer missing from the
    hole onward, which is visible in the output rather than hidden in it."""
    daily = np.array([2.0, 3.0, np.nan, 5.0, 4.0])
    got = to_numpy(accumulate(daily, start=_biofix.FIRST_DAY))
    assert np.isfinite(got[:2]).all()
    assert np.isnan(got[2:]).all()


def test_the_labelled_path_propagates_a_missing_value_too() -> None:
    """The default does the opposite and skips them, so this is asserted on the
    labelled path specifically. Skipping would treat a missing day as zero, choose
    a gap policy for the caller through a keyword nobody wrote, and give the two
    paths different answers for the same input.
    """
    daily = np.array([2.0, 3.0, np.nan, 5.0, 4.0])
    got = to_numpy(accumulate(INPUT_FORMS["labeled"](daily), start=_biofix.FIRST_DAY))
    assert np.isnan(got[2:]).all(), "the labelled cumulative sum skipped the hole"


def test_accumulation_is_in_double_precision_even_from_single() -> None:
    """A chunked scan sums in a different order, so in single precision the answer
    depends on chunk layout. Double precision shrinks that by about seven orders
    of magnitude -- it does not remove it, which is why the cross-form tolerance
    below is not zero."""
    daily = np.asarray(DAILY, dtype=np.float32)
    got = accumulate(daily, start=_biofix.FIRST_DAY)
    # Not through to_numpy, which coerces to float and would report success
    # whatever the engine did -- the mutation that dropped the cast survived this
    # test until it was written this way.
    assert np.asarray(got).dtype == np.float64


def test_a_total_never_falls() -> None:
    """Daily values are floored at zero, so an accumulated total only climbs.
    Every crossing output rests on this: it is what makes "the first day it passed"
    and "is it past now" the same question."""
    got = to_numpy(accumulate(DAILY, start=_biofix.FIRST_DAY))
    assert np.all(np.diff(got) >= 0.0)


# ------------------------------------------------------------ where it starts


def test_start_slices_so_the_result_begins_at_the_biofix() -> None:
    """The earlier days are absent from the answer, not zero and not missing.

    A day before the season was anchored is not a day on which no heat
    accumulated -- it is a day the model does not describe. Calling it zero would
    put a flat run at the head of every curve a reader has to know to ignore.
    """
    got = to_numpy(accumulate(DAILY, start=3))
    assert len(got) == len(DAILY) - 3
    np.testing.assert_allclose(got, np.cumsum(DAILY[3:]))


def test_the_numbers_are_identical_to_slicing_the_array_first() -> None:
    """Which is what makes this a guard rather than a matter of taste."""
    sliced = to_numpy(accumulate(DAILY[2:], start=_biofix.FIRST_DAY))
    started = to_numpy(accumulate(DAILY, start=2))
    np.testing.assert_allclose(started, sliced)


def test_first_day_accumulates_the_whole_array() -> None:
    got = to_numpy(accumulate(DAILY, start=_biofix.FIRST_DAY))
    assert len(got) == len(DAILY)


def test_omitting_start_raises_when_the_parameters_carry_a_biofix_rule() -> None:
    """A CallError rather than an Unanswerable: the code is wrong and a line is
    missing, and a person has to change it."""
    params = acc(biofix=_biofix.FixedDate(month=3, day=1))
    with pytest.raises(_errors.BiofixNotSupplied):
        _engine.accumulate(DAILY, accumulation=params)


def test_passing_none_raises_the_same_way_as_omitting_it() -> None:
    """They are the same call and cannot mean different things, which is the whole
    reason FIRST_DAY exists."""
    params = acc(biofix=_biofix.FixedDate(month=3, day=1))
    with pytest.raises(_errors.BiofixNotSupplied):
        _engine.accumulate(DAILY, accumulation=params, start=None)


def test_omitting_start_is_fine_when_there_is_no_biofix_rule() -> None:
    got = to_numpy(_engine.accumulate(DAILY, accumulation=acc(biofix=None)))
    np.testing.assert_allclose(got, np.cumsum(DAILY))


def test_a_start_outside_the_array_raises() -> None:
    for start in (-1, len(DAILY), len(DAILY) + 5):
        with pytest.raises(_errors.GddkitError):
            accumulate(DAILY, start=start)


# ------------------------------------------------------ every input form agrees

ACCUMULATED_TOLERANCE = 1e-9
"""Not zero, unlike the daily methods.

A cumulative scan sums in a different order per chunk. Even in double precision
that moves some value in every one of 300 measured series, by up to 4.6e-12, so
an exact assertion would fail on a rechunk -- which is not even a change to this
library. 1e-9 sits three orders above the largest measured difference and some
nine below anything a degree-day total means.
"""


def test_every_input_form_produces_the_same_totals() -> None:
    daily = np.array([2.0, 3.0, np.nan, 5.0, 4.0, 1.0, 6.0])
    results = {
        name: to_numpy(accumulate(form(daily), start=_biofix.FIRST_DAY))
        for name, form in INPUT_FORMS.items()
    }
    assert np.isnan(results["plain"]).any(), "the fixture must contain a missing value"
    for name, values in results.items():
        np.testing.assert_allclose(
            values,
            results["plain"],
            equal_nan=True,
            rtol=0,
            atol=ACCUMULATED_TOLERANCE,
            err_msg=f"{name} disagrees with the plain-array result",
        )


@pytest.mark.parametrize("form_name", ["chunked", "labeled_chunked"])
def test_a_chunked_input_is_never_evaluated_while_the_answer_is_built(form_name: str) -> None:
    with ComputeSpy() as spy:
        got = accumulate(INPUT_FORMS[form_name](DAILY), start=_biofix.FIRST_DAY)
    assert not spy.evaluated, "accumulation evaluated a chunked input"
    assert is_chunked(got)


def test_rechunking_along_time_does_not_change_the_answer_beyond_the_tolerance() -> None:
    """The reason accumulation is in double precision. A caller who rechunks has
    not changed this library, and the release policy says a change that moves
    numbers is never a patch -- so the numbers must not move."""
    dask_array = pytest.importorskip("dask.array")
    daily = np.linspace(0.0, 12.0, 365)
    whole = to_numpy(accumulate(dask_array.from_array(daily, chunks=365), start=_biofix.FIRST_DAY))
    split = to_numpy(accumulate(dask_array.from_array(daily, chunks=32), start=_biofix.FIRST_DAY))
    np.testing.assert_allclose(split, whole, rtol=0, atol=ACCUMULATED_TOLERANCE)


# --------------------------------------- an unlabelled input cannot be checked


def test_a_plain_array_warns_that_its_time_axis_was_not_checked() -> None:
    """A plain array carries no dates, so a skipped day cannot be detected.

    `array([2.0, 3.0, 5.0])` could be three consecutive days or days 1, 2 and 47,
    and nothing about the values distinguishes them -- a skipped week simply
    accumulates as though the days were consecutive. The labelled path refuses
    such an input; this path cannot, so it says so.
    """
    with pytest.warns(_errors.UncheckedTimeAxisWarning) as recorded:
        accumulate(DAILY, start=_biofix.FIRST_DAY)
    message = str(recorded[0].message).lower()
    assert "consecutive" in message and "dail" in message


def test_a_labelled_input_does_not_warn_because_it_can_be_checked() -> None:
    """The warning marks the absence of a check, so it must not fire where the
    check is possible -- otherwise it says nothing about which path was taken."""
    import warnings as _warnings

    with _warnings.catch_warnings():
        _warnings.simplefilter("error", _errors.UncheckedTimeAxisWarning)
        accumulate(INPUT_FORMS["labeled"](DAILY), start=_biofix.FIRST_DAY)


def test_a_chunked_array_with_no_labels_warns_like_any_other_plain_input() -> None:
    """Chunking is about how the values are stored, not about whether dates
    exist. A bare dask array has none either."""
    with pytest.warns(_errors.UncheckedTimeAxisWarning):
        accumulate(INPUT_FORMS["chunked"](DAILY), start=_biofix.FIRST_DAY)


def test_the_warning_says_what_the_caller_now_has_to_guarantee() -> None:
    """Reports what was observed -- no dates to check -- and what the caller is
    taking on, rather than telling them they have done something wrong. Passing
    plain arrays is legitimate; it just moves the guarantee."""
    with pytest.warns(_errors.UncheckedTimeAxisWarning) as recorded:
        accumulate(DAILY, start=_biofix.FIRST_DAY)
    message = str(recorded[0].message)
    for blame in ("should not", "must not", "error", "wrong"):
        assert blame not in message.lower(), f"the message blames the caller: {blame!r}"
